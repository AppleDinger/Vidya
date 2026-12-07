"""
Offline Unit & Tracer Verification Suite for Vidya Automated RAGAS Scoring.

Validates EVAL-03 and EVAL-04 contracts (config defaults, .gitignore exclusion,
API key pre-flight gating, isolated eval vectorstore metadata, single-turn RAG
inference, RAGAS 0.4.4 metric imports, and atomic JSON/Markdown reporting)
completely offline.
"""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from langchain_core.documents import Document

# Ensure root directory is on PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import src.config as config
import src.eval_scoring as eval_scoring
from src.eval_dataset import QASampleRecord, save_qa_dataset


class _MockRAGChain:
    """Offline stub mimicking build_rag_chain() runnable."""

    def __init__(self, expected_mode_docs=None):
        self.calls = []
        self.expected_mode_docs = expected_mode_docs or [
            Document(
                page_content="ML-KEM-768 is combined with X25519 in the handshake [Page 3].",
                metadata={"page": 3, "chunk_index": 12, "file_name": "sample.pdf", "relevance_score": 0.91},
            )
        ]

    def invoke(self, payload: dict) -> dict:
        self.calls.append(payload)
        return {
            "answer": f"Grounded answer for: {payload['input']} [Page 3].",
            "context": list(self.expected_mode_docs),
        }


class _MockEvaluateResult:
    """Offline stub mimicking ragas.EvaluationResult with .scores list."""

    def __init__(self, scores: list[dict]):
        self.scores = scores


class _MockVectorStore:
    """Offline stub mimicking Chroma vectorstore."""

    pass


def test_config_and_gitignore():
    print("[1/4] Verifying Phase 3 config constants and .gitignore...")
    assert config.EVAL_RESULTS_DIR == config.DATA_DIR / "eval_results"
    assert config.EVAL_CHROMA_DIR == config.DATA_DIR / "eval_chroma_db"
    assert config.DEFAULT_EVAL_MAX_WORKERS == 1
    assert set(config.EVAL_RETRIEVAL_MODES.keys()) == {"dense_only", "hybrid_rrf", "hybrid_reranked"}
    assert config.EVAL_RETRIEVAL_MODES["dense_only"] == {"use_hybrid": False, "use_reranker": False}
    assert config.EVAL_RETRIEVAL_MODES["hybrid_rrf"] == {"use_hybrid": True, "use_reranker": False}
    assert config.EVAL_RETRIEVAL_MODES["hybrid_reranked"] == {"use_hybrid": True, "use_reranker": True}

    gitignore_text = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "data/eval_chroma_db/" in gitignore_text, ".gitignore must exclude data/eval_chroma_db/"
    print("      Phase 3 config constants and .gitignore verified.")


def test_preflight_api_key_gate():
    print("[2/4] Verifying pre-flight API key gating...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dataset_path = tmp_path / "sample_qa.jsonl"
        pdf_path = tmp_path / "sample.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        record = QASampleRecord(
            sample_id="qa_001",
            user_input="What hybrid key exchange is used?",
            reference="ML-KEM-768 with X25519 [Page 3].",
            reference_contexts=["ML-KEM-768 is combined with X25519."],
            question_type="single_hop_factual",
            source=str(pdf_path),
            file_name="sample.pdf",
            page=3,
            pages=[3],
            chunk_index=12,
            chunk_indices=[12],
            generation_model="gemini-2.5-flash",
            seed=42,
        )
        save_qa_dataset([record], dataset_path, metadata={"source_pdf": str(pdf_path)})

        with patch.object(eval_scoring, "is_api_key_configured", return_value=False), \
             patch.object(eval_scoring, "build_rag_chain", side_effect=AssertionError("Should not build chain")), \
             patch.object(eval_scoring, "load_pdf", side_effect=AssertionError("Should not load PDF")):
            raised = False
            try:
                eval_scoring.run_evaluation(
                    dataset_path=dataset_path,
                    modes=["dense_only"],
                    output_dir=tmp_path / "results",
                    chroma_dir=tmp_path / "eval_chroma",
                    api_key="",
                )
            except ValueError as exc:
                raised = True
                assert "GEMINI_API_KEY" in str(exc)
            assert raised, "Expected ValueError when API key is missing"

            exit_code = eval_scoring.main(["--dataset", str(dataset_path), "--modes", "dense_only"])
            assert exit_code == 1, f"Expected exit code 1, got {exit_code}"
    print("      Pre-flight API key gate verified.")


def test_tracer_end_to_end_single_mode():
    print("[3/4] Verifying end-to-end single-mode scoring tracer...")
    fake_secret = "AIzaSyFakeSecretValueForTesting12345"
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dataset_path = tmp_path / "sample_qa.jsonl"
        pdf_path = tmp_path / "sample.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")
        chroma_dir = tmp_path / "eval_chroma"
        results_dir = tmp_path / "eval_results"

        records = [
            QASampleRecord(
                sample_id="qa_001",
                user_input="What hybrid key exchange is used?",
                reference="ML-KEM-768 with X25519 [Page 3].",
                reference_contexts=["ML-KEM-768 is combined with X25519."],
                question_type="single_hop_factual",
                source=str(pdf_path),
                file_name="sample.pdf",
                page=3,
                pages=[3],
                chunk_index=12,
                chunk_indices=[12],
                generation_model="gemini-2.5-flash",
                seed=42,
            ),
            QASampleRecord(
                sample_id="qa_002",
                user_input="Why is hybrid authentication used?",
                reference="It preserves classical security alongside post-quantum security [Page 4].",
                reference_contexts=["Hybrid authentication preserves classical and PQ security."],
                question_type="technical_definition",
                source=str(pdf_path),
                file_name="sample.pdf",
                page=4,
                pages=[4],
                chunk_index=15,
                chunk_indices=[15],
                generation_model="gemini-2.5-flash",
                seed=42,
            ),
        ]
        save_qa_dataset(records, dataset_path, metadata={"source_pdf": str(pdf_path)})

        mock_chain = _MockRAGChain()
        mock_vs = _MockVectorStore()
        mock_scores = [
            {"faithfulness": 0.95, "answer_relevancy": 0.90, "context_recall": 1.0, "context_precision": 0.85},
            {"faithfulness": float("nan"), "answer_relevancy": 0.88, "context_recall": 0.75, "context_precision": 0.80},
        ]

        with patch.object(eval_scoring, "is_api_key_configured", return_value=True), \
             patch.object(eval_scoring, "load_pdf", return_value=[Document(page_content="text", metadata={"page": 3})]), \
             patch.object(eval_scoring, "chunk_documents", return_value=[Document(page_content="chunk", metadata={"page": 3, "chunk_index": 1})]), \
             patch.object(eval_scoring, "create_or_update_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "get_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "build_rag_chain", return_value=mock_chain), \
             patch.object(eval_scoring, "get_llm", return_value=object()), \
             patch.object(eval_scoring, "get_embeddings", return_value=object()), \
             patch.object(eval_scoring, "LangchainLLMWrapper", side_effect=lambda llm: llm), \
             patch.object(eval_scoring, "LangchainEmbeddingsWrapper", side_effect=lambda emb: emb), \
             patch.object(eval_scoring, "ragas_evaluate", return_value=_MockEvaluateResult(mock_scores)):
            report, json_path, md_path = eval_scoring.run_evaluation(
                dataset_path=dataset_path,
                modes=["dense_only"],
                output_dir=results_dir,
                chroma_dir=chroma_dir,
                api_key=fake_secret,
            )

        assert (chroma_dir / ".eval_index_meta.json").exists(), "Expected .eval_index_meta.json in chroma_dir"
        assert json_path.exists() and md_path.exists()
        assert len(mock_chain.calls) == 2
        assert all(call["chat_history"] == [] for call in mock_chain.calls), "Must invoke in single-turn mode"

        json_text = json_path.read_text(encoding="utf-8")
        md_text = md_path.read_text(encoding="utf-8")
        assert fake_secret not in json_text, "API key leaked into JSON report"
        assert fake_secret not in md_text, "API key leaked into Markdown report"

        parsed = json.loads(json_text)
        assert parsed["modes_evaluated"] == ["dense_only"]
        dense_summary = parsed["summaries"]["dense_only"]
        assert dense_summary["metrics"]["faithfulness"]["valid_count"] == 1
        assert dense_summary["metrics"]["faithfulness"]["failed_count"] == 1
        assert dense_summary["samples"][1]["faithfulness"] is None
        assert report.summaries["dense_only"].metrics["context_recall"].mean == 0.875
    print("      End-to-end single-mode scoring tracer verified.")


def test_ragas_imports_and_metric_names():
    print("[4/9] Verifying ragas.metrics imports and metric names...")
    from ragas.metrics import AnswerRelevancy, ContextPrecision, ContextRecall, Faithfulness

    names = [
        Faithfulness().name,
        AnswerRelevancy().name,
        ContextRecall().name,
        ContextPrecision().name,
    ]
    assert names == ["faithfulness", "answer_relevancy", "context_recall", "context_precision"], f"Unexpected metric names: {names}"
    print("      RAGAS 0.4.4 metric imports and names verified.")


def _make_sample_records(pdf_path: Path) -> list[QASampleRecord]:
    return [
        QASampleRecord(
            sample_id="qa_001",
            user_input="What hybrid key exchange is used?",
            reference="ML-KEM-768 with X25519 [Page 3].",
            reference_contexts=["ML-KEM-768 is combined with X25519."],
            question_type="single_hop_factual",
            source=str(pdf_path),
            file_name=pdf_path.name,
            page=3,
            pages=[3],
            chunk_index=12,
            chunk_indices=[12],
            generation_model="gemini-2.5-flash",
            seed=42,
        ),
        QASampleRecord(
            sample_id="qa_002",
            user_input="How do classical and post-quantum signatures combine?",
            reference="Dual signatures bind both classical and ML-DSA transcripts [Page 5].",
            reference_contexts=["Dual signatures bind classical and ML-DSA transcripts."],
            question_type="multi_context_reasoning",
            source=str(pdf_path),
            file_name=pdf_path.name,
            page=5,
            pages=[5, 6],
            chunk_index=20,
            chunk_indices=[20, 22],
            generation_model="gemini-2.5-flash",
            seed=42,
        ),
        QASampleRecord(
            sample_id="qa_003",
            user_input="What is partially hybrid PQC authentication?",
            reference="It pairs classical certificates with post-quantum key exchange [Page 2].",
            reference_contexts=["Partially hybrid PQC auth pairs classical certs with PQ KEM."],
            question_type="technical_definition",
            source=str(pdf_path),
            file_name=pdf_path.name,
            page=2,
            pages=[2],
            chunk_index=8,
            chunk_indices=[8],
            generation_model="gemini-2.5-flash",
            seed=42,
        ),
    ]


def test_three_mode_comparison_and_aggregations():
    print("[5/9] Verifying 3-mode comparison, deltas, question_type breakdowns, and lowest samples...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dataset_path = tmp_path / "pqc_qa.jsonl"
        pdf_path = tmp_path / "sample.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")
        chroma_dir = tmp_path / "eval_chroma"
        results_dir = tmp_path / "eval_results"

        records = _make_sample_records(pdf_path)
        save_qa_dataset(records, dataset_path, metadata={"source_pdf": str(pdf_path)})

        chain_configs = []

        def _fake_build_rag_chain(**kwargs):
            use_hybrid = kwargs.get("use_hybrid", False)
            use_reranker = kwargs.get("use_reranker", False)
            chain_configs.append((use_hybrid, use_reranker))
            rel_score = 0.94 if use_reranker else None
            docs = [
                Document(
                    page_content="ML-KEM-768 is combined with X25519 [Page 3].",
                    metadata={
                        "page": 3,
                        "chunk_index": 12,
                        "file_name": "sample.pdf",
                        **({"relevance_score": rel_score} if rel_score is not None else {}),
                    },
                )
            ]
            return _MockRAGChain(expected_mode_docs=docs)

        mode_scores = [
            _MockEvaluateResult([
                {"faithfulness": 0.70, "answer_relevancy": 0.75, "context_recall": 0.80, "context_precision": 0.65},
                {"faithfulness": 0.80, "answer_relevancy": 0.85, "context_recall": 0.70, "context_precision": 0.75},
                {"faithfulness": 0.90, "answer_relevancy": 0.80, "context_recall": 0.90, "context_precision": 0.85},
            ]),
            _MockEvaluateResult([
                {"faithfulness": 0.85, "answer_relevancy": 0.82, "context_recall": 0.90, "context_precision": 0.80},
                {"faithfulness": 0.85, "answer_relevancy": 0.88, "context_recall": 0.80, "context_precision": 0.85},
                {"faithfulness": 0.95, "answer_relevancy": 0.85, "context_recall": 0.95, "context_precision": 0.90},
            ]),
            _MockEvaluateResult([
                {"faithfulness": 0.90, "answer_relevancy": 0.90, "context_recall": 0.95, "llm_context_precision_with_reference": 0.92},
                {"faithfulness": 0.92, "answer_relevancy": 0.92, "context_recall": 0.90, "llm_context_precision_with_reference": 0.90},
                {"faithfulness": 0.98, "answer_relevancy": 0.94, "context_recall": 1.00, "llm_context_precision_with_reference": 0.96},
            ]),
        ]

        mock_vs = _MockVectorStore()
        with patch.object(eval_scoring, "is_api_key_configured", return_value=True), \
             patch.object(eval_scoring, "load_pdf", return_value=[Document(page_content="text", metadata={"page": 3})]), \
             patch.object(eval_scoring, "chunk_documents", return_value=[Document(page_content="chunk", metadata={"page": 3, "chunk_index": 1})]), \
             patch.object(eval_scoring, "create_or_update_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "get_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "build_rag_chain", side_effect=_fake_build_rag_chain), \
             patch.object(eval_scoring, "get_llm", return_value=object()), \
             patch.object(eval_scoring, "get_embeddings", return_value=object()), \
             patch.object(eval_scoring, "LangchainLLMWrapper", side_effect=lambda llm: llm), \
             patch.object(eval_scoring, "LangchainEmbeddingsWrapper", side_effect=lambda emb: emb), \
             patch.object(eval_scoring, "ragas_evaluate", side_effect=mode_scores):
            report, json_path, md_path = eval_scoring.run_evaluation(
                dataset_path=dataset_path,
                output_dir=results_dir,
                chroma_dir=chroma_dir,
                api_key="test-key-not-real",
                sleep_fn=lambda _: None,
            )

        assert report.modes_evaluated == ["dense_only", "hybrid_rrf", "hybrid_reranked"]
        assert chain_configs == [(False, False), (True, False), (True, True)]

        reranked = report.summaries["hybrid_reranked"]
        assert reranked.samples[0].retrieved_chunks[0].relevance_score == 0.94
        assert reranked.metrics["context_precision"].mean is not None
        assert reranked.metrics["context_precision"].valid_count == 3
        assert reranked.deltas_vs_dense_only["faithfulness"] > 0
        assert report.summaries["dense_only"].deltas_vs_dense_only["faithfulness"] == 0.0

        assert set(reranked.by_question_type.keys()) == {
            "single_hop_factual",
            "multi_context_reasoning",
            "technical_definition",
        }
        assert len(reranked.lowest_scoring_samples) == 3
        assert "error" in reranked.lowest_scoring_samples[0]

        md_text = md_path.read_text(encoding="utf-8")
        assert "Delta vs `dense_only`" in md_text
        assert "Per-Question-Type Breakdown" in md_text
        assert "Lowest-Scoring" in md_text
    print("      3-mode comparison and multi-level aggregations verified.")


def test_nan_and_midrun_failure_resilience():
    print("[6/9] Verifying NaN and mid-run failure resilience...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dataset_path = tmp_path / "pqc_qa.jsonl"
        pdf_path = tmp_path / "sample.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")
        chroma_dir = tmp_path / "eval_chroma"
        out_json = tmp_path / "results" / "partial_eval_report.json"

        records = _make_sample_records(pdf_path)[:2]
        save_qa_dataset(records, dataset_path, metadata={"source_pdf": str(pdf_path)})

        class _PartialFailChain:
            def __init__(self):
                self.count = 0

            def invoke(self, payload: dict) -> dict:
                self.count += 1
                if self.count == 2:
                    raise RuntimeError("Simulated inference crash with key=AIzaSySecretLeak999")
                return {
                    "answer": "ML-KEM-768 with X25519 [Page 3].",
                    "context": [
                        Document(
                            page_content="ML-KEM-768 is combined with X25519.",
                            metadata={"page": 3, "chunk_index": 12, "file_name": "sample.pdf"},
                        )
                    ],
                }

        mock_vs = _MockVectorStore()
        with patch.object(eval_scoring, "is_api_key_configured", return_value=True), \
             patch.object(eval_scoring, "load_pdf", return_value=[Document(page_content="text", metadata={"page": 3})]), \
             patch.object(eval_scoring, "chunk_documents", return_value=[Document(page_content="chunk", metadata={"page": 3, "chunk_index": 1})]), \
             patch.object(eval_scoring, "create_or_update_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "get_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "build_rag_chain", return_value=_PartialFailChain()), \
             patch.object(eval_scoring, "get_llm", return_value=object()), \
             patch.object(eval_scoring, "get_embeddings", return_value=object()), \
             patch.object(eval_scoring, "LangchainLLMWrapper", side_effect=lambda llm: llm), \
             patch.object(eval_scoring, "LangchainEmbeddingsWrapper", side_effect=lambda emb: emb), \
             patch.object(
                 eval_scoring,
                 "ragas_evaluate",
                 return_value=_MockEvaluateResult([
                     {"faithfulness": 0.9, "answer_relevancy": float("nan"), "context_recall": 1.0, "context_precision": 0.8}
                 ]),
             ):
            exit_code = eval_scoring.main([
                "--dataset", str(dataset_path),
                "--modes", "dense_only",
                "--output", str(out_json),
                "--chroma-dir", str(chroma_dir),
                "--request-delay", "0",
            ])

        assert exit_code == 0, f"Expected exit 0 with partial valid scores, got {exit_code}"
        raw_json = out_json.read_text(encoding="utf-8")
        assert "NaN" not in raw_json
        assert "AIzaSySecretLeak999" not in raw_json
        parsed = json.loads(raw_json)
        dense_samples = parsed["summaries"]["dense_only"]["samples"]
        assert dense_samples[0]["answer_relevancy"] is None
        assert dense_samples[1]["faithfulness"] is None
        assert dense_samples[1]["error"]

        # Now test 0 valid scores across the entire run -> must persist partial report AND exit 1
        out_zero = tmp_path / "results" / "zero_eval_report.json"
        with patch.object(eval_scoring, "is_api_key_configured", return_value=True), \
             patch.object(eval_scoring, "load_pdf", return_value=[Document(page_content="text", metadata={"page": 3})]), \
             patch.object(eval_scoring, "chunk_documents", return_value=[Document(page_content="chunk", metadata={"page": 3, "chunk_index": 1})]), \
             patch.object(eval_scoring, "create_or_update_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "get_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "build_rag_chain", side_effect=lambda **kw: _MockRAGChain()), \
             patch.object(eval_scoring, "get_llm", return_value=object()), \
             patch.object(eval_scoring, "get_embeddings", return_value=object()), \
             patch.object(eval_scoring, "LangchainLLMWrapper", side_effect=lambda llm: llm), \
             patch.object(eval_scoring, "LangchainEmbeddingsWrapper", side_effect=lambda emb: emb), \
             patch.object(
                 eval_scoring,
                 "ragas_evaluate",
                 return_value=_MockEvaluateResult([
                     {"faithfulness": float("nan"), "answer_relevancy": float("nan"), "context_recall": float("nan"), "context_precision": float("nan")},
                     {"faithfulness": float("nan"), "answer_relevancy": float("nan"), "context_recall": float("nan"), "context_precision": float("nan")},
                 ]),
             ):
            zero_exit = eval_scoring.main([
                "--dataset", str(dataset_path),
                "--modes", "dense_only",
                "--output", str(out_zero),
                "--chroma-dir", str(chroma_dir),
                "--request-delay", "0",
            ])

        assert zero_exit == 1, f"Expected exit 1 when zero valid scores exist, got {zero_exit}"
        assert out_zero.exists(), "Partial diagnostic report must still be persisted when 0 valid scores exist"
    print("      NaN and mid-run failure resilience verified.")


def test_rate_limit_retry_and_perday_model_fallback():
    print("[7/9] Verifying 429/503 retry backoff and PerDay model rotation...")
    sleeps: list[float] = []
    attempts = {"count": 0}

    def _transient_then_ok(model_name: str):
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise RuntimeError("429 RESOURCE_EXHAUSTED: rate limit")
        return {"ok": True, "model": model_name}

    result, used_model = eval_scoring._invoke_with_resilience(
        _transient_then_ok,
        model_name="gemini-2.5-flash",
        max_retries=3,
        sleep_fn=sleeps.append,
    )
    assert result["ok"] is True
    assert used_model == "gemini-2.5-flash"
    assert sleeps == [4.0, 8.0], f"Expected exponential backoff [4.0, 8.0], got {sleeps}"

    # PerDay error must rotate immediately to next model in AVAILABLE_LLM_MODELS
    seen_models: list[str] = []
    sleeps_perday: list[float] = []

    def _perday_then_fallback(model_name: str):
        seen_models.append(model_name)
        if model_name == config.AVAILABLE_LLM_MODELS[0]:
            raise RuntimeError("429 Quota exceeded: RequestsPerDay limit reached")
        return {"ok": True, "model": model_name}

    res2, used2 = eval_scoring._invoke_with_resilience(
        _perday_then_fallback,
        model_name=config.AVAILABLE_LLM_MODELS[0],
        max_retries=3,
        sleep_fn=sleeps_perday.append,
    )
    assert res2["ok"] is True
    assert seen_models[:2] == [config.AVAILABLE_LLM_MODELS[0], config.AVAILABLE_LLM_MODELS[1]]
    assert used2 == config.AVAILABLE_LLM_MODELS[1]
    assert sleeps_perday == [], "PerDay error should rotate immediately without backoff sleep"
    print("      Rate-limit retry and PerDay model fallback verified.")


def test_eval_vectorstore_cache_and_rebuild():
    print("[8/9] Verifying eval vectorstore cache reuse and --rebuild-index...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        pdf_path = tmp_path / "sample.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")
        chroma_dir = tmp_path / "eval_chroma"
        mock_vs = _MockVectorStore()

        with patch.object(eval_scoring, "load_pdf", return_value=[Document(page_content="text", metadata={"page": 1})]) as m_load, \
             patch.object(eval_scoring, "chunk_documents", return_value=[Document(page_content="chunk", metadata={"page": 1, "chunk_index": 0})]) as m_chunk, \
             patch.object(eval_scoring, "create_or_update_vectorstore", return_value=mock_vs) as m_create, \
             patch.object(eval_scoring, "get_vectorstore", return_value=mock_vs) as m_get:
            # 1st call: builds index
            eval_scoring.ensure_eval_vectorstore(pdf_path, chroma_dir=chroma_dir, chunk_size=1000, chunk_overlap=200)
            assert m_load.call_count == 1
            assert m_create.call_count == 1

            # 2nd call: reuses index
            eval_scoring.ensure_eval_vectorstore(pdf_path, chroma_dir=chroma_dir, chunk_size=1000, chunk_overlap=200, rebuild_index=False)
            assert m_load.call_count == 1
            assert m_create.call_count == 1
            assert m_get.call_count == 1

            # 3rd call with rebuild_index=True: rebuilds index
            eval_scoring.ensure_eval_vectorstore(pdf_path, chroma_dir=chroma_dir, chunk_size=1000, chunk_overlap=200, rebuild_index=True)
            assert m_load.call_count == 2
            assert m_chunk.call_count == 2
            assert m_create.call_count == 2
    print("      Eval vectorstore cache reuse and rebuild verified.")


def test_cli_flags_and_meta_manifest():
    print("[9/9] Verifying full CLI flags, .meta.json manifest loading, and validation...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dataset_path = tmp_path / "custom_qa.jsonl"
        pdf_path = tmp_path / "custom.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")
        chroma_dir = tmp_path / "custom_chroma"
        output_json = tmp_path / "out" / "custom_eval_report.json"

        records = _make_sample_records(pdf_path)
        save_qa_dataset(
            records,
            dataset_path,
            metadata={"source_pdf": str(pdf_path), "chunk_size": 777, "chunk_overlap": 111},
        )

        captured_vs_kwargs = {}

        def _fake_ensure_vs(**kwargs):
            captured_vs_kwargs.update(kwargs)
            return _MockVectorStore()

        with patch.object(eval_scoring, "is_api_key_configured", return_value=True), \
             patch.object(eval_scoring, "ensure_eval_vectorstore", side_effect=_fake_ensure_vs), \
             patch.object(eval_scoring, "build_rag_chain", return_value=_MockRAGChain()), \
             patch.object(eval_scoring, "get_llm", return_value=object()), \
             patch.object(eval_scoring, "get_embeddings", return_value=object()), \
             patch.object(eval_scoring, "LangchainLLMWrapper", side_effect=lambda llm: llm), \
             patch.object(eval_scoring, "LangchainEmbeddingsWrapper", side_effect=lambda emb: emb), \
             patch.object(
                 eval_scoring,
                 "ragas_evaluate",
                 return_value=_MockEvaluateResult([
                     {"faithfulness": 0.9, "answer_relevancy": 0.9, "context_recall": 0.9, "context_precision": 0.9}
                 ]),
             ):
            exit_code = eval_scoring.main([
                "--dataset", str(dataset_path),
                "--modes", "dense_only",
                "--max-samples", "1",
                "--output", str(output_json),
                "--request-delay", "0",
                "--judge-model", "gemini-2.5-flash",
                "--k", "5",
                "--pdf", str(pdf_path),
                "--chroma-dir", str(chroma_dir),
                "--rebuild-index",
            ])

        assert exit_code == 0
        assert output_json.exists()
        assert captured_vs_kwargs["chunk_size"] == 777
        assert captured_vs_kwargs["chunk_overlap"] == 111
        assert captured_vs_kwargs["rebuild_index"] is True
        parsed = json.loads(output_json.read_text(encoding="utf-8"))
        assert parsed["retrieval_k"] == 5
        assert len(parsed["summaries"]["dense_only"]["samples"]) == 1

        # Invalid arguments must return exit code 1 cleanly
        assert eval_scoring.main(["--dataset", str(dataset_path), "--modes", "not_a_mode"]) == 1
        assert eval_scoring.main(["--dataset", str(dataset_path), "--max-samples", "0"]) == 1
        assert eval_scoring.main(["--dataset", str(dataset_path), "--k", "0"]) == 1
    print("      Full CLI flags and .meta.json manifest verified.")


if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Evaluation Scoring Tests")
    print("========================================")
    try:
        test_config_and_gitignore()
        test_preflight_api_key_gate()
        test_tracer_end_to_end_single_mode()
        test_ragas_imports_and_metric_names()
        test_three_mode_comparison_and_aggregations()
        test_nan_and_midrun_failure_resilience()
        test_rate_limit_retry_and_perday_model_fallback()
        test_eval_vectorstore_cache_and_rebuild()
        test_cli_flags_and_meta_manifest()
        print("\nAll evaluation scoring tests passed successfully!")
    except Exception as exc:
        print(f"\nEvaluation scoring test failed: {exc}")
        sys.exit(1)
