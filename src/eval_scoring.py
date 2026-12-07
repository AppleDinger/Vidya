"""
Automated RAGAS Scoring Suite for Vidya.

Evaluates Vidya's retrieval and grounding quality across retrieval configurations
(`dense_only`, `hybrid_rrf`, `hybrid_reranked`) using RAGAS 0.4.4 reference-grounded
metrics (Faithfulness, AnswerRelevancy, ContextRecall, ContextPrecision) against an
isolated ChromaDB index and persists atomic JSON and Markdown diagnostic reports.
"""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

# Ensure project root is on sys.path for direct script execution
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import BaseModel, Field
from ragas import EvaluationDataset, RunConfig, SingleTurnSample
from ragas import evaluate as ragas_evaluate
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import (
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    Faithfulness,
)

from src.chain import build_rag_chain, get_llm
from src.config import (
    AVAILABLE_LLM_MODELS,
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_EVAL_DATASET_PATH,
    DEFAULT_EVAL_MAX_RETRIES,
    DEFAULT_EVAL_MAX_WORKERS,
    DEFAULT_EVAL_RAGAS_MAX_RETRIES,
    DEFAULT_EVAL_RAGAS_MAX_WAIT,
    DEFAULT_EVAL_RAGAS_TIMEOUT,
    DEFAULT_EVAL_REQUEST_DELAY_SECONDS,
    DEFAULT_EVAL_SCHEMA_VERSION,
    DEFAULT_LLM_MODEL,
    DEFAULT_RETRIEVAL_K,
    DEFAULT_TEMPERATURE,
    EVAL_CHROMA_DIR,
    EVAL_RESULTS_DIR,
    EVAL_RETRIEVAL_MODES,
    get_active_api_key,
    is_api_key_configured,
)
from src.eval_dataset import QASampleRecord, _atomic_write_text, load_qa_dataset
from src.ingestion import (
    chunk_documents,
    create_or_update_vectorstore,
    get_embeddings,
    get_vectorstore,
    load_pdf,
)

METRIC_NAMES: Tuple[str, ...] = (
    "faithfulness",
    "answer_relevancy",
    "context_recall",
    "context_precision",
)

_TRANSIENT_ERROR_TOKENS: Tuple[str, ...] = (
    "429",
    "RESOURCE_EXHAUSTED",
    "503",
    "UNAVAILABLE",
    "500",
    "INTERNAL",
)

_SECRET_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"AIza[0-9A-Za-z\-_]{10,}"),
    re.compile(r"(GEMINI_API_KEY|GOOGLE_API_KEY)\s*=\s*[^\s,;]+", re.IGNORECASE),
)


class RetrievedChunkLineage(BaseModel):
    """Auditable chunk provenance captured during single-turn RAG inference."""

    page: int
    chunk_index: int
    file_name: str
    relevance_score: Optional[float] = None


class SampleScoreRecord(BaseModel):
    """Per-sample RAG inference output, chunk lineage, and RAGAS metric scores."""

    sample_id: str
    question_type: str
    user_input: str
    reference: str
    generated_answer: str
    retrieved_contexts: List[str]
    retrieved_chunks: List[RetrievedChunkLineage]
    faithfulness: Optional[float] = None
    answer_relevancy: Optional[float] = None
    context_recall: Optional[float] = None
    context_precision: Optional[float] = None
    latency_ms: float
    error: Optional[str] = None


class MetricAggregateStats(BaseModel):
    """Summary statistics for a single RAGAS metric across evaluated samples."""

    mean: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    valid_count: int = 0
    failed_count: int = 0


class ModeAggregateSummary(BaseModel):
    """Aggregated RAGAS metrics and per-sample diagnostics for one retrieval mode."""

    mode: str
    use_hybrid: bool
    use_reranker: bool
    metrics: Dict[str, MetricAggregateStats] = Field(default_factory=dict)
    deltas_vs_dense_only: Dict[str, Optional[float]] = Field(default_factory=dict)
    by_question_type: Dict[str, Dict[str, MetricAggregateStats]] = Field(default_factory=dict)
    lowest_scoring_samples: List[Dict[str, Any]] = Field(default_factory=list)
    samples: List[SampleScoreRecord] = Field(default_factory=list)


class EvalReport(BaseModel):
    """Top-level evaluation report persisted to JSON and Markdown."""

    schema_version: str
    dataset_path: str
    source_pdf: str
    judge_model: str
    embedding_model: str
    retrieval_k: int
    modes_evaluated: List[str]
    generated_at: str
    summaries: Dict[str, ModeAggregateSummary]


def _ensure_active_api_key(api_key: Optional[str] = None) -> str:
    """
    Verifies that a Gemini/Google API key is configured before any GenAI or RAGAS call.

    Returns:
        The resolved non-empty API key string.

    Raises:
        ValueError: If neither an explicit key nor a configured environment key exists.
    """
    explicit = (api_key or "").strip()
    if explicit and not explicit.startswith("your_"):
        return explicit
    if is_api_key_configured():
        return get_active_api_key()
    raise ValueError(
        "GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured. Please set GEMINI_API_KEY "
        "in your .env or environment variables before running automated RAGAS scoring."
    )


def _sanitize_score(value: Any) -> Optional[float]:
    """Converts NaN, infinite, or missing metric values to None for strict JSON safety."""
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(numeric) or math.isinf(numeric):
        return None
    return round(numeric, 6)


def _redact_secrets(text: str, extra_secrets: Sequence[str] = ()) -> str:
    """Strips API keys and credential patterns from diagnostic error messages."""
    cleaned = text
    for secret in extra_secrets:
        if secret and len(secret) >= 8:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def _invoke_with_resilience(
    fn: Callable[[str], Any],
    model_name: str = DEFAULT_LLM_MODEL,
    max_retries: int = DEFAULT_EVAL_MAX_RETRIES,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Tuple[Any, str]:
    """
    Executes `fn(candidate_model)` with bounded exponential backoff on transient
    429/500/503/RESOURCE_EXHAUSTED errors and immediate rotation across
    `AVAILABLE_LLM_MODELS` on PerDay/RequestsPerDay quota exhaustion.
    """
    candidates = list(dict.fromkeys([model_name, *AVAILABLE_LLM_MODELS]))
    last_exc: Optional[Exception] = None

    for candidate_model in candidates:
        for attempt in range(max_retries):
            try:
                return fn(candidate_model), candidate_model
            except Exception as exc:
                last_exc = exc
                err_msg = str(exc)
                is_daily_limit = "PerDay" in err_msg or "RequestsPerDay" in err_msg
                if is_daily_limit:
                    break

                is_transient = any(token in err_msg for token in _TRANSIENT_ERROR_TOKENS)
                if is_transient and attempt < max_retries - 1:
                    delay = min(62.0, float(2 ** (attempt + 2)))
                    sleep_fn(delay)
                    continue
                if is_transient:
                    break
                raise

    assert last_exc is not None
    raise last_exc


def _to_repo_posix_path(path_obj: Path) -> str:
    """Converts a path to a POSIX string relative to PROJECT_ROOT when possible."""
    resolved = path_obj.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def ensure_eval_vectorstore(
    pdf_path: str | Path,
    chroma_dir: str | Path = EVAL_CHROMA_DIR,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    rebuild_index: bool = False,
    api_key: Optional[str] = None,
) -> Any:
    """
    Builds or reuses an isolated ChromaDB vectorstore for evaluation in `chroma_dir`.

    Tracks index parameters in `.eval_index_meta.json` inside `chroma_dir` so repeated
    evaluation runs reuse the existing index unless `rebuild_index=True` or parameters change.
    """
    pdf_obj = Path(pdf_path)
    if not pdf_obj.exists():
        raise FileNotFoundError(f"Source PDF not found for evaluation indexing: {pdf_path}")

    chroma_path = Path(chroma_dir)
    chroma_path.mkdir(parents=True, exist_ok=True)
    meta_path = chroma_path / ".eval_index_meta.json"
    source_posix = _to_repo_posix_path(pdf_obj)

    if not rebuild_index and meta_path.exists():
        try:
            existing_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if (
                existing_meta.get("source_pdf") == source_posix
                and existing_meta.get("chunk_size") == chunk_size
                and existing_meta.get("chunk_overlap") == chunk_overlap
            ):
                return get_vectorstore(persist_directory=chroma_path, api_key=api_key)
        except Exception:
            pass

    docs = load_pdf(pdf_obj)
    chunks = chunk_documents(docs, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    vectorstore = create_or_update_vectorstore(
        chunks,
        persist_directory=chroma_path,
        api_key=api_key,
        replace_existing=True,
    )
    index_meta = {
        "source_pdf": source_posix,
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
        "num_chunks": len(chunks),
        "indexed_at": datetime.now(timezone.utc).isoformat(),
    }
    _atomic_write_text(
        meta_path,
        json.dumps(index_meta, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
    )
    return vectorstore


def _build_ragas_metrics() -> List[Any]:
    """Instantiates the 4 reference-grounded RAGAS 0.4.x evaluation metrics."""
    return [
        Faithfulness(),
        AnswerRelevancy(strictness=1),
        ContextRecall(),
        ContextPrecision(),
    ]


def _compute_metric_stats(values: Sequence[Optional[float]]) -> MetricAggregateStats:
    """Computes mean, min, max, valid_count, and failed_count over sanitized scores."""
    valid = [v for v in values if v is not None]
    failed_count = len(values) - len(valid)
    if not valid:
        return MetricAggregateStats(valid_count=0, failed_count=failed_count)
    return MetricAggregateStats(
        mean=round(sum(valid) / len(valid), 6),
        min=round(min(valid), 6),
        max=round(max(valid), 6),
        valid_count=len(valid),
        failed_count=failed_count,
    )


def aggregate_eval_results(
    mode: str,
    use_hybrid: bool,
    use_reranker: bool,
    samples: Sequence[SampleScoreRecord],
) -> ModeAggregateSummary:
    """Computes overall, per-question-type, and lowest-scoring aggregates for one mode."""
    metrics_summary = {
        metric: _compute_metric_stats([getattr(sample, metric) for sample in samples])
        for metric in METRIC_NAMES
    }

    grouped: Dict[str, List[SampleScoreRecord]] = {}
    for sample in samples:
        grouped.setdefault(sample.question_type, []).append(sample)

    by_question_type: Dict[str, Dict[str, MetricAggregateStats]] = {}
    for q_type, group_samples in sorted(grouped.items()):
        by_question_type[q_type] = {
            metric: _compute_metric_stats([getattr(s, metric) for s in group_samples])
            for metric in METRIC_NAMES
        }

    scored_rows: List[Tuple[float, SampleScoreRecord]] = []
    for sample in samples:
        available = [getattr(sample, m) for m in METRIC_NAMES if getattr(sample, m) is not None]
        avg_score = (sum(available) / len(available)) if available else -1.0
        scored_rows.append((avg_score, sample))

    scored_rows.sort(key=lambda item: item[0])
    lowest = [
        {
            "sample_id": s.sample_id,
            "question_type": s.question_type,
            "mean_score": round(avg, 6) if avg >= 0 else None,
            "user_input": s.user_input,
            "error": s.error,
        }
        for avg, s in scored_rows[:3]
    ]

    return ModeAggregateSummary(
        mode=mode,
        use_hybrid=use_hybrid,
        use_reranker=use_reranker,
        metrics=metrics_summary,
        deltas_vs_dense_only={},
        by_question_type=by_question_type,
        lowest_scoring_samples=lowest,
        samples=list(samples),
    )


def _extract_metric_score(score_dict: Dict[str, Any], metric_name: str) -> Optional[float]:
    """Extracts a metric score defensively across RAGAS 0.4.x key aliases."""
    if metric_name == "context_precision":
        raw = score_dict.get("context_precision")
        if raw is None:
            raw = score_dict.get("llm_context_precision_with_reference")
        return _sanitize_score(raw)
    return _sanitize_score(score_dict.get(metric_name))


def score_retrieval_mode(
    mode: str,
    records: Sequence[QASampleRecord],
    vectorstore: Any,
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    judge_model: str = DEFAULT_LLM_MODEL,
    api_key: Optional[str] = None,
    request_delay_seconds: float = DEFAULT_EVAL_REQUEST_DELAY_SECONDS,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> ModeAggregateSummary:
    """
    Executes single-turn RAG inference for `mode` and scores all samples with RAGAS.
    """
    mode_cfg = EVAL_RETRIEVAL_MODES[mode]
    use_hybrid = bool(mode_cfg["use_hybrid"])
    use_reranker = bool(mode_cfg["use_reranker"])

    chains_by_model: Dict[str, Any] = {}

    def _get_chain(model_id: str) -> Any:
        if model_id not in chains_by_model:
            chains_by_model[model_id] = build_rag_chain(
                vectorstore=vectorstore,
                retrieval_k=retrieval_k,
                model_name=model_id,
                api_key=api_key,
                use_hybrid=use_hybrid,
                use_reranker=use_reranker,
            )
        return chains_by_model[model_id]

    ragas_samples: List[SingleTurnSample] = []
    valid_inference_rows: List[Dict[str, Any]] = []
    sample_records_by_idx: Dict[int, SampleScoreRecord] = {}
    extra_secrets = [api_key] if api_key else []

    for idx, record in enumerate(records):
        if idx > 0 and request_delay_seconds > 0:
            sleep_fn(request_delay_seconds)

        start = time.perf_counter()
        try:
            output, _ = _invoke_with_resilience(
                lambda m: _get_chain(m).invoke({"input": record.user_input, "chat_history": []}),
                model_name=judge_model,
                sleep_fn=sleep_fn,
            )
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

            generated_answer = str(output.get("answer", ""))
            context_docs = list(output.get("context", []) or [])
            retrieved_contexts = [str(doc.page_content) for doc in context_docs]
            retrieved_chunks = [
                RetrievedChunkLineage(
                    page=int(doc.metadata.get("page", 0) or 0),
                    chunk_index=int(doc.metadata.get("chunk_index", 0) or 0),
                    file_name=str(doc.metadata.get("file_name", "")),
                    relevance_score=_sanitize_score(doc.metadata.get("relevance_score")),
                )
                for doc in context_docs
            ]

            ragas_samples.append(
                SingleTurnSample(
                    user_input=record.user_input,
                    response=generated_answer,
                    retrieved_contexts=retrieved_contexts,
                    reference=record.reference,
                    reference_contexts=list(record.reference_contexts),
                )
            )
            valid_inference_rows.append(
                {
                    "idx": idx,
                    "record": record,
                    "generated_answer": generated_answer,
                    "retrieved_contexts": retrieved_contexts,
                    "retrieved_chunks": retrieved_chunks,
                    "latency_ms": latency_ms,
                }
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            sample_records_by_idx[idx] = SampleScoreRecord(
                sample_id=record.sample_id,
                question_type=record.question_type,
                user_input=record.user_input,
                reference=record.reference,
                generated_answer="",
                retrieved_contexts=[],
                retrieved_chunks=[],
                latency_ms=latency_ms,
                error=_redact_secrets(f"RAG inference failed: {exc}", extra_secrets),
            )

    if valid_inference_rows:
        eval_dataset = EvaluationDataset(samples=ragas_samples)
        run_config = RunConfig(
            max_workers=DEFAULT_EVAL_MAX_WORKERS,
            max_retries=DEFAULT_EVAL_RAGAS_MAX_RETRIES,
            max_wait=DEFAULT_EVAL_RAGAS_MAX_WAIT,
            timeout=DEFAULT_EVAL_RAGAS_TIMEOUT,
        )
        wrapped_embeddings = LangchainEmbeddingsWrapper(get_embeddings(api_key=api_key))

        def _run_ragas(candidate_model: str) -> Any:
            wrapped_llm = LangchainLLMWrapper(
                get_llm(model_name=candidate_model, temperature=DEFAULT_TEMPERATURE, api_key=api_key)
            )
            return ragas_evaluate(
                dataset=eval_dataset,
                metrics=_build_ragas_metrics(),
                llm=wrapped_llm,
                embeddings=wrapped_embeddings,
                run_config=run_config,
                raise_exceptions=False,
                allow_nest_asyncio=False,
            )

        ragas_error: Optional[str] = None
        scores_list: List[Dict[str, Any]] = []
        try:
            eval_result, _ = _invoke_with_resilience(
                _run_ragas,
                model_name=judge_model,
                sleep_fn=sleep_fn,
            )
            scores_list = list(getattr(eval_result, "scores", []) or [])
        except Exception as exc:
            ragas_error = _redact_secrets(f"RAGAS evaluation failed: {exc}", extra_secrets)

        for pos, row in enumerate(valid_inference_rows):
            record = row["record"]
            score_dict = scores_list[pos] if pos < len(scores_list) else {}
            sample_error = ragas_error
            faithfulness = _extract_metric_score(score_dict, "faithfulness")
            answer_relevancy = _extract_metric_score(score_dict, "answer_relevancy")
            context_recall = _extract_metric_score(score_dict, "context_recall")
            context_precision = _extract_metric_score(score_dict, "context_precision")
            if sample_error is None and any(
                val is None
                for val in (faithfulness, answer_relevancy, context_recall, context_precision)
            ):
                sample_error = "One or more RAGAS metrics returned null/invalid."

            sample_records_by_idx[row["idx"]] = SampleScoreRecord(
                sample_id=record.sample_id,
                question_type=record.question_type,
                user_input=record.user_input,
                reference=record.reference,
                generated_answer=row["generated_answer"],
                retrieved_contexts=row["retrieved_contexts"],
                retrieved_chunks=row["retrieved_chunks"],
                faithfulness=faithfulness,
                answer_relevancy=answer_relevancy,
                context_recall=context_recall,
                context_precision=context_precision,
                latency_ms=row["latency_ms"],
                error=sample_error,
            )

    ordered_samples = [sample_records_by_idx[i] for i in range(len(records))]
    return aggregate_eval_results(
        mode=mode,
        use_hybrid=use_hybrid,
        use_reranker=use_reranker,
        samples=ordered_samples,
    )


def render_eval_markdown(report: EvalReport) -> str:
    """Renders a human-readable Markdown summary of the RAGAS evaluation report."""
    lines = [
        "# Vidya Automated RAGAS Evaluation Summary",
        "",
        f"- **Dataset:** `{report.dataset_path}`",
        f"- **Source PDF:** `{report.source_pdf}`",
        f"- **Judge Model:** `{report.judge_model}`",
        f"- **Embedding Model:** `{report.embedding_model}`",
        f"- **Retrieval K:** `{report.retrieval_k}`",
        f"- **Modes Evaluated:** `{', '.join(report.modes_evaluated)}`",
        f"- **Generated At:** `{report.generated_at}`",
        "",
        "## Mode Comparison",
        "",
        "| Mode | Faithfulness | Answer Relevancy | Context Recall | Context Precision | Valid / Failed |",
        "|------|--------------|------------------|----------------|-------------------|----------------|",
    ]
    for mode in report.modes_evaluated:
        summary = report.summaries[mode]
        cells = []
        valid_total = 0
        failed_total = 0
        for metric in METRIC_NAMES:
            stats = summary.metrics[metric]
            valid_total += stats.valid_count
            failed_total += stats.failed_count
            cells.append(f"{stats.mean:.4f}" if stats.mean is not None else "N/A")
        lines.append(
            f"| `{mode}` | " + " | ".join(cells) + f" | {valid_total} / {failed_total} |"
        )

    if any(summary.deltas_vs_dense_only for summary in report.summaries.values()):
        lines.extend(
            [
                "",
                "## Delta vs `dense_only`",
                "",
                "| Mode | Faithfulness Δ | Answer Relevancy Δ | Context Recall Δ | Context Precision Δ |",
                "|------|----------------|--------------------|------------------|---------------------|",
            ]
        )
        for mode in report.modes_evaluated:
            summary = report.summaries[mode]
            delta_cells = []
            for metric in METRIC_NAMES:
                delta = summary.deltas_vs_dense_only.get(metric)
                delta_cells.append(f"{delta:+.4f}" if delta is not None else "N/A")
            lines.append(f"| `{mode}` | " + " | ".join(delta_cells) + " |")

    lines.extend(
        [
            "",
            "## Per-Question-Type Breakdown",
            "",
            "| Mode | Question Type | Faithfulness | Answer Relevancy | Context Recall | Context Precision |",
            "|------|---------------|--------------|------------------|----------------|-------------------|",
        ]
    )
    for mode in report.modes_evaluated:
        summary = report.summaries[mode]
        for q_type, metric_map in summary.by_question_type.items():
            q_cells = []
            for metric in METRIC_NAMES:
                stats = metric_map.get(metric)
                q_cells.append(
                    f"{stats.mean:.4f}" if stats and stats.mean is not None else "N/A"
                )
            lines.append(f"| `{mode}` | `{q_type}` | " + " | ".join(q_cells) + " |")

    lines.extend(
        [
            "",
            "## Lowest-Scoring & Diagnostic Samples",
            "",
            "| Mode | Sample ID | Question Type | Mean Score | Error |",
            "|------|-----------|---------------|------------|-------|",
        ]
    )
    for mode in report.modes_evaluated:
        summary = report.summaries[mode]
        for row in summary.lowest_scoring_samples:
            score_str = f"{row['mean_score']:.4f}" if row.get("mean_score") is not None else "N/A"
            err_str = str(row.get("error") or "-").replace("|", "/").replace("\n", " ")
            lines.append(
                f"| `{mode}` | `{row['sample_id']}` | `{row['question_type']}` | {score_str} | {err_str} |"
            )

    lines.append("")
    return "\n".join(lines)


def save_eval_report(
    report: EvalReport,
    output_path: str | Path,
) -> Tuple[Path, Path]:
    """
    Atomically persists `EvalReport` as strict JSON (`allow_nan=False`) and sibling Markdown.
    """
    json_path = Path(output_path)
    if json_path.name.endswith("_eval_report.json"):
        md_name = json_path.name.replace("_eval_report.json", "_eval_summary.md")
    else:
        md_name = f"{json_path.stem}_summary.md"
    md_path = json_path.with_name(md_name)

    json_payload = json.dumps(
        report.model_dump(),
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    ) + "\n"
    md_payload = render_eval_markdown(report)

    _atomic_write_text(json_path, json_payload)
    _atomic_write_text(md_path, md_payload)
    return json_path, md_path


def _load_dataset_manifest(dataset_path: Path) -> Dict[str, Any]:
    """Reads sibling `.meta.json` manifest when present."""
    meta_path = dataset_path.with_suffix(".meta.json")
    if meta_path.exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))
    return {}


def _resolve_source_pdf(
    dataset_path: Path,
    records: Sequence[QASampleRecord],
    manifest: Optional[Dict[str, Any]] = None,
    pdf_override: Optional[str | Path] = None,
) -> Path:
    """Resolves the source PDF path from override, sibling `.meta.json`, or first QA record."""
    source_candidate = str(pdf_override).strip() if pdf_override else ""
    if not source_candidate:
        meta = manifest if manifest is not None else _load_dataset_manifest(dataset_path)
        source_candidate = str(meta.get("source_pdf", "")).strip()
    if not source_candidate and records:
        source_candidate = str(records[0].source).strip()
    if not source_candidate:
        raise ValueError("Unable to determine source PDF path from dataset metadata or records.")

    pdf_path = Path(source_candidate)
    if not pdf_path.is_absolute():
        pdf_path = (PROJECT_ROOT / pdf_path).resolve()
    if not pdf_path.exists():
        raise FileNotFoundError(f"Source PDF does not exist: {pdf_path}")
    return pdf_path


def _compute_deltas_vs_dense_only(summaries: Dict[str, ModeAggregateSummary]) -> None:
    """Populates `deltas_vs_dense_only` on every mode summary when `dense_only` is present."""
    baseline = summaries.get("dense_only")
    if baseline is None:
        return
    for summary in summaries.values():
        deltas: Dict[str, Optional[float]] = {}
        for metric in METRIC_NAMES:
            base_mean = baseline.metrics[metric].mean
            mode_mean = summary.metrics[metric].mean
            if base_mean is not None and mode_mean is not None:
                deltas[metric] = round(mode_mean - base_mean, 6)
            else:
                deltas[metric] = None
        summary.deltas_vs_dense_only = deltas


def _count_valid_scores(report: EvalReport) -> int:
    """Counts total valid non-null RAGAS metric scores across all modes."""
    return sum(
        stats.valid_count
        for summary in report.summaries.values()
        for stats in summary.metrics.values()
    )


def run_evaluation(
    dataset_path: str | Path = DEFAULT_EVAL_DATASET_PATH,
    modes: Optional[Sequence[str]] = None,
    max_samples: Optional[int] = None,
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    judge_model: str = DEFAULT_LLM_MODEL,
    output_path: Optional[str | Path] = None,
    output_dir: str | Path = EVAL_RESULTS_DIR,
    pdf_path: Optional[str | Path] = None,
    chroma_dir: str | Path = EVAL_CHROMA_DIR,
    rebuild_index: bool = False,
    request_delay_seconds: float = DEFAULT_EVAL_REQUEST_DELAY_SECONDS,
    api_key: Optional[str] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Tuple[EvalReport, Path, Path]:
    """
    Runs the automated RAGAS evaluation pipeline and saves JSON + Markdown reports.
    """
    if max_samples is not None and max_samples <= 0:
        raise ValueError(f"--max-samples must be >= 1, got {max_samples}")
    if retrieval_k <= 0:
        raise ValueError(f"--k must be >= 1, got {retrieval_k}")
    if request_delay_seconds < 0:
        raise ValueError(f"--request-delay must be >= 0, got {request_delay_seconds}")

    resolved_key = _ensure_active_api_key(api_key)

    ds_path = Path(dataset_path)
    records = load_qa_dataset(ds_path)
    if not records:
        raise ValueError(f"Evaluation dataset is empty: {ds_path}")
    if max_samples is not None:
        records = records[:max_samples]

    manifest = _load_dataset_manifest(ds_path)
    resolved_pdf = _resolve_source_pdf(
        ds_path,
        records,
        manifest=manifest,
        pdf_override=pdf_path,
    )
    chunk_size = int(manifest.get("chunk_size", DEFAULT_CHUNK_SIZE) or DEFAULT_CHUNK_SIZE)
    chunk_overlap = int(manifest.get("chunk_overlap", DEFAULT_CHUNK_OVERLAP) or DEFAULT_CHUNK_OVERLAP)

    selected_modes = list(modes) if modes else list(EVAL_RETRIEVAL_MODES.keys())
    invalid_modes = [m for m in selected_modes if m not in EVAL_RETRIEVAL_MODES]
    if invalid_modes:
        raise ValueError(
            f"Invalid retrieval mode(s): {invalid_modes}. "
            f"Valid modes: {list(EVAL_RETRIEVAL_MODES.keys())}"
        )

    vectorstore = ensure_eval_vectorstore(
        pdf_path=resolved_pdf,
        chroma_dir=chroma_dir,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        rebuild_index=rebuild_index,
        api_key=resolved_key,
    )

    summaries: Dict[str, ModeAggregateSummary] = {}
    for mode_idx, mode in enumerate(selected_modes):
        if mode_idx > 0 and request_delay_seconds > 0:
            sleep_fn(request_delay_seconds)
        summaries[mode] = score_retrieval_mode(
            mode=mode,
            records=records,
            vectorstore=vectorstore,
            retrieval_k=retrieval_k,
            judge_model=judge_model,
            api_key=resolved_key,
            request_delay_seconds=request_delay_seconds,
            sleep_fn=sleep_fn,
        )

    _compute_deltas_vs_dense_only(summaries)

    report = EvalReport(
        schema_version=DEFAULT_EVAL_SCHEMA_VERSION,
        dataset_path=_to_repo_posix_path(ds_path),
        source_pdf=_to_repo_posix_path(resolved_pdf),
        judge_model=judge_model,
        embedding_model=DEFAULT_EMBEDDING_MODEL,
        retrieval_k=retrieval_k,
        modes_evaluated=selected_modes,
        generated_at=datetime.now(timezone.utc).isoformat(),
        summaries=summaries,
    )

    stem = ds_path.stem.removesuffix("_qa")
    if output_path is not None:
        out_candidate = Path(output_path)
        if out_candidate.suffix.lower() == ".json":
            out_candidate.parent.mkdir(parents=True, exist_ok=True)
            report_path = out_candidate
        else:
            out_candidate.mkdir(parents=True, exist_ok=True)
            report_path = out_candidate / f"{stem}_eval_report.json"
    else:
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        report_path = out_dir / f"{stem}_eval_report.json"

    json_path, md_path = save_eval_report(report, report_path)
    return report, json_path, md_path


def _parse_modes_arg(raw_modes: Sequence[str]) -> List[str]:
    """Parses space- or comma-separated mode tokens from CLI arguments."""
    parsed: List[str] = []
    for token in raw_modes:
        for part in token.split(","):
            cleaned = part.strip()
            if cleaned:
                parsed.append(cleaned)
    return parsed


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint for Vidya automated RAGAS scoring."""
    parser = argparse.ArgumentParser(
        description="Run automated RAGAS scoring across Vidya retrieval configurations."
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default=str(DEFAULT_EVAL_DATASET_PATH),
        help="Path to the synthetic QA evaluation JSONL dataset.",
    )
    parser.add_argument(
        "--modes",
        nargs="+",
        default=list(EVAL_RETRIEVAL_MODES.keys()),
        help=f"Retrieval modes to evaluate ({', '.join(EVAL_RETRIEVAL_MODES.keys())}).",
    )
    parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Maximum number of QA samples to evaluate from the dataset.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output JSON report file path or directory (defaults to data/eval_results/).",
    )
    parser.add_argument(
        "--request-delay",
        type=float,
        default=DEFAULT_EVAL_REQUEST_DELAY_SECONDS,
        help="Delay in seconds between Free Tier API requests.",
    )
    parser.add_argument(
        "--judge-model",
        type=str,
        default=DEFAULT_LLM_MODEL,
        help="Gemini model used for RAG inference and RAGAS judging.",
    )
    parser.add_argument(
        "--k",
        "--retrieval-k",
        dest="k",
        type=int,
        default=DEFAULT_RETRIEVAL_K,
        help="Number of chunks retrieved per query.",
    )
    parser.add_argument(
        "--pdf",
        type=str,
        default=None,
        help="Optional override path to source PDF (defaults to .meta.json source_pdf).",
    )
    parser.add_argument(
        "--chroma-dir",
        type=str,
        default=str(EVAL_CHROMA_DIR),
        help="Isolated ChromaDB directory for evaluation indexing.",
    )
    parser.add_argument(
        "--rebuild-index",
        action="store_true",
        help="Force rebuild of the isolated evaluation ChromaDB index.",
    )
    args = parser.parse_args(argv)

    try:
        modes = _parse_modes_arg(args.modes)
        report, json_path, md_path = run_evaluation(
            dataset_path=args.dataset,
            modes=modes,
            max_samples=args.max_samples,
            retrieval_k=args.k,
            judge_model=args.judge_model,
            output_path=args.output,
            pdf_path=args.pdf,
            chroma_dir=args.chroma_dir,
            rebuild_index=args.rebuild_index,
            request_delay_seconds=args.request_delay,
        )
        print(f"Saved RAGAS evaluation JSON report: {json_path}")
        print(f"Saved RAGAS evaluation Markdown summary: {md_path}")
        if _count_valid_scores(report) == 0:
            print("ERROR: Zero valid RAGAS metric scores were produced across all modes.")
            return 1
        return 0
    except Exception as exc:
        print(f"ERROR: {_redact_secrets(str(exc))}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
