# Phase 3: Automated Scoring Suite - Research

**Researched:** 2026-12-07
**Domain:** RAGAS Automated Evaluation Pipeline (`ragas` 0.4.4 + LangChain 1.4.7 + Google Gemini + ChromaDB)
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Add the official `ragas` library to `requirements.txt` and wrap Vidya's Gemini LLM and embedding models via RAGAS's LangChain adapters to compute standard *Faithfulness*, *Answer Relevance*, *Context Recall*, and *Context Precision* scores — **Reversibility:** `costly` — replacing `ragas` later requires rewriting judge adapters, metric invocation, and `requirements.txt`.
- **D-02:** Use the 4 reference-grounded RAGAS metric variants aligned with Phase 2's `to_ragas_records()` schema (`user_input`, `reference`, `reference_contexts`, plus runtime `response` and `retrieved_contexts`), and verify scoring and aggregation offline in `tests/test_eval_scoring.py` using mocked `evaluate()` / LLM / embedding stubs.
- **D-03:** Configure RAGAS execution for sequential / low-concurrency Free Tier safety (`RunConfig(max_workers=1)`) paired with Vidya's existing rate-limit pacing and exponential backoff retries on transient `429`/`500`/`503`/`RESOURCE_EXHAUSTED` errors.
- **D-04:** Power the RAGAS judge evaluator with `DEFAULT_LLM_MODEL` (`gemini-2.5-flash`, `temperature=0.0`) and `DEFAULT_EMBEDDING_MODEL` (`models/gemini-embedding-001`) from `src/config.py`, supporting an optional `--judge-model` CLI override and `AVAILABLE_LLM_MODELS` quota fallback on `429`/`503`.
- **D-05:** Evaluate against an isolated, cached ChromaDB vectorstore directory (`data/eval_chroma_db/`, added to `.gitignore`) built from the dataset's source PDF via `src/ingestion.py` so scoring never pollutes or depends on interactive UI uploads in `data/chroma_db/`. Reuse the cached index across runs when PDF/chunk metadata match, support `--rebuild-index` to force re-ingestion, and support `--chroma-dir` to target a custom vectorstore.
- **D-06:** Execute all three retrieval configurations in a single comparison pass by default — `dense_only` (`use_hybrid=False, use_reranker=False`), `hybrid_rrf` (`use_hybrid=True, use_reranker=False`), and `hybrid_reranked` (`use_hybrid=True, use_reranker=True`) — with `--modes` CLI filtering to run any subset.
- **D-07:** Invoke Vidya's actual `build_rag_chain()` runnable from `src/chain.py` in single-turn mode (`chat_history=[]`) using `src/config.py` retrieval defaults (`DEFAULT_RETRIEVAL_K`, `DEFAULT_HYBRID_CANDIDATES_K`, `DEFAULT_DENSE_WEIGHT`, `DEFAULT_SPARSE_WEIGHT`, `DEFAULT_RERANKER_MODEL`), reading `source_pdf`, `chunk_size`, and `chunk_overlap` from the sibling `.meta.json` manifest when present (overridable via `--pdf` and `--k`).
- **D-08:** Persist both a structured JSON evaluation report (machine-readable schema for Phase 4 regression benchmarking) and a human-readable Markdown comparison summary under a centralized `EVAL_RESULTS_DIR` (`data/eval_results/`) defined in `src/config.py`, using atomic file writes (`os.replace`).
- **D-09:** Record a full audit payload per evaluated sample and retrieval mode: `sample_id`, `question_type`, `user_input`, `reference`, `generated_answer`, retrieved chunk lineage (`page`, `chunk_index`, `relevance_score`), all 4 metric scores, latency (`ms`), and per-sample/metric `error` details.
- **D-10:** Include multi-level summary aggregations in the JSON and Markdown outputs: per-mode aggregate scores (`mean`, `min`, `max`, valid/failed counts), deltas vs. the `dense_only` baseline, per-`question_type` score breakdowns (`single_hop_factual`, `multi_context_reasoning`, `technical_definition`), and highlighted lowest-scoring samples for debugging.
- **D-11:** Track the validated baseline evaluation report for `Partially_Hybrid_PQC_Auth` in git (free of secrets/API keys) so Phase 4 and reviewers can inspect real baseline scores, while supporting `--output` for custom ad-hoc runs.
- **D-12:** Implement scoring in a dedicated `src/eval_scoring.py` module (mirroring `src/eval_dataset.py` and adhering to `ARCHITECTURE.md` DAG boundaries) exporting typed Pydantic models and reusable Python entry points (`run_evaluation()`, mode-scoring and report-saving helpers for Phase 4) plus a `main(argv)` CLI (`python -m src.eval_scoring` / `python src/eval_scoring.py`).
- **D-13:** Provide ergonomic CLI flags including `--dataset` (defaulting to `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`), `--modes`, `--max-samples`, `--output`, `--request-delay`, `--judge-model`, `--k`, `--pdf`, `--chroma-dir`, and `--rebuild-index`.
- **D-14:** Handle mid-run sample or metric failures gracefully: record `None` (`null` in JSON) plus an `error` string for failed samples or `NaN` RAGAS scores, compute aggregates over valid non-null scores, and still persist partial diagnostic artifacts so quota exhaustion does not discard prior work.
- **D-15:** Gate all GenAI calls with `is_api_key_configured()` before running; exit non-zero (`1`) on pre-flight errors (missing key, missing dataset/PDF) or if zero valid scores are produced, exit `0` when diagnostics succeed (leaving metric threshold pass/fail gates to Phase 4), and execute a live PQC scoring validation run during Phase 3 verification.
- **D-16:** Preserve Vidya's zero-hallucination mandate (`temperature=0.0`), centralized `src/config.py` constants, strict `src/` layer boundaries, Windows-safe `pathlib.Path` / ChromaDB SQLite handling, PEP 8 + type annotations + Google/Sphinx docstrings, and offline script-style unit testing (`tests/test_*.py` with plain `assert` and `__main__` runner).

### the agent's Discretion
- Exact internal `ragas` version pin (`ragas>=...` in `requirements.txt`) compatible with Python 3.13 + `langchain>=1.x`, exact Pydantic model field names beyond required lineage/scores, exact Markdown formatting, and exact default output filenames under `data/eval_results/`.

### Deferred Ideas (OUT OF SCOPE)
- Configurable minimum RAGAS metric threshold enforcement and CI pass/fail exit codes (`EVAL-05`, `EVAL-06`) — Phase 4
- Streamlit Cloud deployment & Docker containerization (`v0.6`) and portfolio demo video (`v0.7`)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| EVAL-03 | Automated evaluation runner computes RAGAS *Faithfulness*, *Answer Relevance*, *Context Recall*, and *Context Precision* scores against Vidya's retrieval and Gemini synthesis pipeline. | Verified `ragas==0.4.4` resolves cleanly in `./venv` (Python 3.13.15 + `langchain==1.4.7` + `langchain-core==1.7.0` + `langchain-google-genai==4.4.2`). `ragas.evaluate()` accepts `EvaluationDataset([SingleTurnSample(...)])`, `LangchainLLMWrapper(get_llm(...))`, `LangchainEmbeddingsWrapper(get_embeddings(...))`, `RunConfig(max_workers=1)`, and the 4 `ragas.metrics` classes (`Faithfulness`, `AnswerRelevancy`/`ResponseRelevancy`, `ContextRecall`, `ContextPrecision`/`LLMContextPrecisionWithReference`). |
| EVAL-04 | Evaluation suite produces per-sample diagnostics and aggregate score summaries supporting comparison across retrieval modes (dense-only vs. hybrid BM25+RRF vs. FlashRank reranked). | `build_rag_chain()` (`src/chain.py:169-226`) directly accepts `use_hybrid` and `use_reranker` booleans and returns `{"answer": str, "context": List[Document]}` with `page`, `chunk_index`, and `relevance_score` metadata. `src/eval_scoring.py` can execute all 3 modes against an isolated `data/eval_chroma_db/` index, compute per-mode `mean`/`min`/`max`/valid/failed counts, deltas vs. `dense_only`, per-`question_type` breakdowns, and lowest-scoring samples, persisting JSON + Markdown atomically under `data/eval_results/`. |
</phase_requirements>

## Summary

Phase 3 implements `src/eval_scoring.py` to empirically evaluate Vidya's retrieval and Gemini synthesis pipeline over the Phase 2 synthetic QA dataset (`data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`) using `ragas`. Direct inspection of the `ragas==0.4.4` wheel against the project's `./venv` (`Python 3.13.15`, `langchain==1.4.7`, `langchain-core==1.7.0`, `langchain-google-genai==4.4.2`, `langchain-community==0.4.2`) confirms that `ragas==0.4.4` resolves with zero dependency conflicts and ships pre-built Windows `cp313-win_amd64` wheels for all native extensions.

A critical API distinction in `ragas==0.4.4` was uncovered during wheel inspection: `ragas` v0.4 introduced `ragas.metrics.collections` (whose `BaseMetric` inherits from `SimpleBaseMetric` and explicitly rejects `LangchainLLMWrapper`), while `ragas.evaluate()` still requires legacy `ragas.metrics.base.Metric` subclasses imported from `ragas.metrics` (`Faithfulness`, `AnswerRelevancy` / `ResponseRelevancy`, `ContextRecall`, `ContextPrecision` / `LLMContextPrecisionWithReference`) and works seamlessly with `LangchainLLMWrapper` and `LangchainEmbeddingsWrapper`. Because D-01 and D-02 lock `evaluate()` + LangChain wrappers + mocked `evaluate()` offline testing, `src/eval_scoring.py` must import the 4 metric classes from `ragas.metrics` (specifically `Faithfulness`, `AnswerRelevancy`, `ContextRecall`, `ContextPrecision`, whose `.name` attributes are `"faithfulness"`, `"answer_relevancy"`, `"context_recall"`, and `"context_precision"`).

**Primary recommendation:** Pin `ragas>=0.4.0,<0.5.0` in `requirements.txt`, use `ragas.evaluate(..., allow_nest_asyncio=False, raise_exceptions=False)` with `RunConfig(max_workers=1)`, `LangchainLLMWrapper`, `LangchainEmbeddingsWrapper`, and the 4 `ragas.metrics` classes, and wrap both RAG chain inference and RAGAS evaluation with Vidya's Free Tier rate-limit pacing and `AVAILABLE_LLM_MODELS` fallback.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Eval configuration & paths (`EVAL_RESULTS_DIR`, `EVAL_CHROMA_DIR`, mode definitions) | Configuration (`src/config.py`) | — | Single source of truth for paths, defaults, and API key checks (`CONVENTIONS.md`, D-16) |
| Isolated eval vectorstore build/reuse/reset | Ingestion (`src/ingestion.py`) | Scoring (`src/eval_scoring.py`) | Reuses `load_pdf()`, `chunk_documents()`, `create_or_update_vectorstore()`, `get_vectorstore()`, and Windows SQLite lock handling (`src/ingestion.py:173-324`) |
| Single-turn RAG inference per retrieval mode | Reasoning & Retrieval (`src/chain.py`) | Scoring (`src/eval_scoring.py`) | Calls `build_rag_chain(use_hybrid=..., use_reranker=...)` with `chat_history=[]` (D-07) |
| RAGAS judge wrapping, scoring, aggregation, & reporting | Scoring (`src/eval_scoring.py`) | — | New evaluation orchestration layer sitting alongside `src/eval_dataset.py` in the acyclic DAG (`src/eval_scoring.py` → `src/chain.py` → `src/ingestion.py` → `src/config.py`) |
| Offline unit & mocked integration tests | Verification (`tests/test_eval_scoring.py`) | — | Script-style `assert` suite matching `tests/test_eval_dataset.py` (D-02, D-16) |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `ragas` [WARNING: flagged as suspicious — verify before using.] | `>=0.4.0,<0.5.0` (verified `0.4.4` on PyPI) | Reference-grounded RAG evaluation (`evaluate()`, `EvaluationDataset`, `SingleTurnSample`, `RunConfig`, `LangchainLLMWrapper`, `LangchainEmbeddingsWrapper`, `Faithfulness`, `AnswerRelevancy`, `ContextRecall`, `ContextPrecision`) | Locked by D-01/D-02; `0.4.4` is the latest release compatible with `langchain 1.4.7` and Python `3.13.15` `[VERIFIED: pip index versions ragas, pip install --dry-run ragas]` |
| `langchain-google-genai` | `4.4.2` (installed) | Gemini LLM (`ChatGoogleGenerativeAI`) and embeddings (`GoogleGenerativeAIEmbeddings`) | Already in `requirements.txt` and `./venv` `[VERIFIED: pip show langchain-google-genai]` |
| `pydantic` | `2.14.1` (installed) | Typed diagnostic schemas (`SampleScoreRecord`, `ModeAggregateSummary`, `EvalReport`, etc.) | Already used by `src/eval_dataset.py:27,59-91` `[VERIFIED: pip show langchain-core, src/eval_dataset.py:27]` |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `pandas` | `3.1.0` (installed) | `EvaluationResult.to_pandas()` fallback / inspection | Installed in `./venv`; `EvaluationResult.scores` (`List[Dict[str, Any]]`) also provides direct dict access without DataFrame overhead `[VERIFIED: ragas/dataset_schema.py:428-462]` |
| `chromadb` / `langchain-chroma` | installed | Isolated `data/eval_chroma_db/` vectorstore | Already in `requirements.txt`; reused via `src/ingestion.py` `[VERIFIED: requirements.txt:5-6]` |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `ragas.metrics` + `evaluate()` + `LangchainLLMWrapper` | `ragas.metrics.collections` + `llm_factory()` + `@experiment` | `collections` rejects `LangchainLLMWrapper` (`ragas/metrics/collections/base.py:13-22`) and requires `google-genai` async client wiring via `llm_factory` rather than Vidya's `get_llm()`/`get_embeddings()`. Violates D-01/D-02/D-04. |
| `ContextPrecision()` (`name="context_precision"`) | `LLMContextPrecisionWithReference()` (`name="llm_context_precision_with_reference"`) | `ContextPrecision` is a direct subclass of `LLMContextPrecisionWithReference` (`ragas/metrics/_context_precision.py:311-312`) with the cleaner `"context_precision"` column name. Both compute identical scores. |

**Installation:**
```bash
pip install "ragas>=0.4.0,<0.5.0"
```

**Version verification:**
```text
.\venv\Scripts\python.exe -m pip index versions ragas
-> ragas (0.4.4)
.\venv\Scripts\python.exe -m pip install --dry-run ragas
-> Would install appdirs-1.4.4 datasets-5.2.0 dill-0.4.1 diskcache-5.6.3 docstring_parser-0.18.0 instructor-1.18.0 multiprocess-0.70.19 nest-asyncio-1.6.0 networkx-3.7 ragas-0.4.4 scikit-network-0.33.5 scipy-1.18.1
```
All dependencies resolve cleanly with zero conflicts against `langchain==1.4.7`, `langchain-core==1.7.0`, `langchain-community==0.4.2`, `langchain-google-genai==4.4.2`, and `Python 3.13.15`.

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| `ragas` [WARNING: flagged as suspicious — verify before using.] | PyPI | `0.4.4` published `2026-11-14` (package active since `0.0.1`) | `null` (PyPI API does not expose weekly downloads) | `https://github.com/vibrantlabsai/ragas` | `[SUS]` | Flagged (`too-new` on latest `0.4.4`, `unknown-downloads`) — planner must add a `checkpoint:human-verify` before `pip install`; locked by D-01 in `03-CONTEXT.md`. |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** `ragas` (official VibrantLabsAI RAG evaluation library, locked by user decision D-01; flagged by automated heuristic solely because `0.4.4` was published recently and PyPI omits download counts).

## Architecture Patterns

### System Architecture Diagram

```text
  [CLI / Python Caller]
         │
         ▼
  Pre-flight Gate (is_api_key_configured(), dataset JSONL + .meta.json, PDF exists)
         │
         ▼
  Isolated Eval Vectorstore (data/eval_chroma_db/ + .eval_index_meta.json)
    ├─ Cache hit (source_pdf, chunk_size, chunk_overlap match & not --rebuild-index) ─► get_vectorstore()
    └─ Cache miss / --rebuild-index ─► load_pdf() ─► chunk_documents() ─► create_or_update_vectorstore(replace_existing=True)
         │
         ▼
  For each retrieval mode in [--modes] (default: dense_only, hybrid_rrf, hybrid_reranked):
    ├─ build_rag_chain(vectorstore, use_hybrid=..., use_reranker=..., retrieval_k=...)
    ├─ For each QASampleRecord (with --request-delay pacing & 429/503 model fallback):
    │     └─ chain.invoke({"input": user_input, "chat_history": []}) ─► answer, retrieved_contexts, chunk lineage, latency_ms
    ├─ Build EvaluationDataset([SingleTurnSample(...)]) for valid inferences
    └─ ragas.evaluate(dataset, metrics=[4], llm=LangchainLLMWrapper, embeddings=LangchainEmbeddingsWrapper,
                      run_config=RunConfig(max_workers=1), raise_exceptions=False, allow_nest_asyncio=False)
         │
         ▼
  Aggregator (per-mode mean/min/max/valid/failed, deltas vs dense_only, per-question_type, lowest-scoring samples)
         │
         ▼
  Atomic Dual-Format Persistence (_atomic_write_text -> os.replace)
    ├─ data/eval_results/<stem>_eval_report.json
    └─ data/eval_results/<stem>_eval_summary.md
```

### Recommended Project Structure
```text
src/
├── config.py          # Add EVAL_RESULTS_DIR, EVAL_CHROMA_DIR, eval scoring defaults & mode definitions
├── ingestion.py       # Reused as-is for isolated eval_chroma_db indexing
├── chain.py           # Reused as-is for build_rag_chain(use_hybrid, use_reranker)
├── eval_dataset.py    # Reused for load_qa_dataset(), to_ragas_records(), _atomic_write_text()
└── eval_scoring.py    # NEW: RAGAS scoring runner, mode comparison, aggregation, JSON/MD reporting, CLI
tests/
└── test_eval_scoring.py  # NEW: Offline unit & mocked integration tests
data/
├── eval_chroma_db/    # NEW (gitignored): Isolated ChromaDB for evaluation
└── eval_results/      # NEW: JSON + Markdown reports (baseline Partially_Hybrid_PQC_Auth tracked in git)
```

### Pattern 1: Isolated Eval Vectorstore with Sidecar Manifest
**What:** Maintain a sidecar JSON manifest (e.g., `data/eval_chroma_db/.eval_index_meta.json`) recording `source_pdf`, `chunk_size`, `chunk_overlap`, `embedding_model`, and `total_chunks`.
**When to use:** Every `run_evaluation()` invocation (D-05).
**Behavior:**
- On startup, if `not rebuild_index` and `chroma_dir` exists with a matching manifest (`source_pdf`, `chunk_size`, `chunk_overlap`), reuse `get_vectorstore(persist_directory=chroma_dir)`.
- Otherwise, call `load_pdf(pdf_path)` → `chunk_documents(docs, chunk_size=..., chunk_overlap=...)` → `create_or_update_vectorstore(chunks, persist_directory=chroma_dir, replace_existing=True)` and write the sidecar manifest atomically.
- On Windows, never call `shutil.rmtree(chroma_dir)` directly if a `Chroma` instance is open; `create_or_update_vectorstore(..., replace_existing=True)` already uses `_clear_collection_entries()` (`src/ingestion.py:146-170`) with `PermissionError` fallback.

### Pattern 2: Mode Matrix Execution via `build_rag_chain()`
**What:** Define canonical mode configs in `src/config.py`:
- `dense_only`: `{"use_hybrid": False, "use_reranker": False}`
- `hybrid_rrf`: `{"use_hybrid": True, "use_reranker": False}`
- `hybrid_reranked`: `{"use_hybrid": True, "use_reranker": True}`
**When to use:** Iterating `--modes` in `run_evaluation()` (D-06, D-07).
**Behavior:**
- Invoke `chain.invoke({"input": record.user_input, "chat_history": []})` with `time.perf_counter()` timing (`latency_ms`).
- Extract `generated_answer = str(result.get("answer", ""))` and `context_docs = result.get("context", [])`.
- Extract chunk lineage from each `Document.metadata`: `page`, `chunk_index`, `file_name`, `relevance_score` (present when `use_reranker=True` via `FlashrankRerank`).
- If `chain.invoke(...)` raises a transient `429`/`503`/`RESOURCE_EXHAUSTED` error, retry with exponential backoff and fall back across `AVAILABLE_LLM_MODELS` (rebuilding the chain for the fallback model). If all retries fail for a sample, record `error` and `None` scores for that sample and continue.

### Pattern 3: RAGAS 0.4.4 `evaluate()` with LangChain Wrappers & Free Tier Safety
**What:** Wrap Vidya's `get_llm(model_name=judge_model, temperature=DEFAULT_TEMPERATURE)` in `LangchainLLMWrapper` and `get_embeddings()` in `LangchainEmbeddingsWrapper`.
**When to use:** Scoring the `EvaluationDataset` produced by Pattern 2 (D-01, D-02, D-03, D-04).
**Verified `ragas==0.4.4` API:**
- Imports:
  - `from ragas import EvaluationDataset, SingleTurnSample, evaluate` (`ragas/evaluation.py:15-19,383`)
  - `from ragas.run_config import RunConfig` (`ragas/run_config.py:19`)
  - `from ragas.llms import LangchainLLMWrapper` (`ragas/llms/base.py`)
  - `from ragas.embeddings import LangchainEmbeddingsWrapper` (`ragas/embeddings/base.py:260`)
  - `from ragas.metrics import Faithfulness, AnswerRelevancy, ContextRecall, ContextPrecision` (`ragas/metrics/__init__.py:131,140,142,150`)
- Call `evaluate(dataset=eval_dataset, metrics=metrics, llm=wrapped_llm, embeddings=wrapped_embeddings, run_config=RunConfig(max_workers=1, max_retries=..., timeout=...), raise_exceptions=False, show_progress=..., allow_nest_asyncio=False)`.
- Why `allow_nest_asyncio=False`? Avoids patching Python's global `asyncio` event loop in CLI/script execution (`ragas/evaluation.py:475-479`).

### Anti-Patterns to Avoid
- **Importing from `ragas.metrics.collections` with `evaluate()`:** In `ragas==0.4.4`, `collections` metrics inherit from `SimpleBaseMetric`, not `Metric`, causing `evaluate()` (`ragas/evaluation.py:132-135`) to raise `TypeError: All metrics must be initialised metric objects` and `BaseMetric._validate_llm()` to reject `LangchainLLMWrapper`.
- **Using `data/chroma_db/` for evaluation:** Pollutes interactive Streamlit UI state and fails if UI holds SQLite locks. Always use `EVAL_CHROMA_DIR` (`data/eval_chroma_db/`) or `--chroma-dir`.
- **Letting `NaN` leak into JSON:** `json.dumps(float("nan"))` produces non-standard `NaN` in Python's `json` module unless sanitized. Convert `math.isnan(val)` to `None` (`null` in JSON) before serialization (D-14).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Faithfulness / Answer Relevance / Context Recall / Context Precision scoring | Custom LLM-as-judge prompts | `ragas.evaluate()` with `Faithfulness`, `AnswerRelevancy`, `ContextRecall`, `ContextPrecision` | Standard statement decomposition, NLI verification, reverse-question cosine similarity, and rank-weighted AP@K |
| Dataset loading & RAGAS projection | Custom JSONL reader | `load_qa_dataset()` & `to_ragas_records()` from `src/eval_dataset.py` | Already validates `QASampleRecord` and preserves lineage (`src/eval_dataset.py:712-759`) |
| Atomic UTF-8 file writes | Direct `Path.write_text()` | `_atomic_write_text()` (or shared helper) using `NamedTemporaryFile` + `os.replace` | Prevents truncated JSON/Markdown artifacts on mid-run interruption (`src/eval_dataset.py:622-646`) |
| PDF ingestion & hybrid/reranked retrieval | Direct `PyPDFLoader` or `BM25Retriever` | `load_pdf()`, `chunk_documents()`, `create_or_update_vectorstore()`, `build_rag_chain()` | Preserves 1-indexed pages, `chunk_index`, `_ResilientGoogleEmbeddings`, and `FlashrankRerank` `relevance_score` |

## Common Pitfalls

### Pitfall 1: `ragas.metrics` vs `ragas.metrics.collections` in `ragas==0.4.4`
**What goes wrong:** Using `from ragas.metrics.collections import Faithfulness` with `evaluate()` and `LangchainLLMWrapper` raises `TypeError` in `aevaluate()` (`ragas/evaluation.py:132-135`) and rejects `LangchainLLMWrapper` (`ragas/metrics/collections/base.py:21`).
**How to avoid:** Import `Faithfulness`, `AnswerRelevancy`, `ContextRecall`, `ContextPrecision` from `ragas.metrics`. Optionally filter `DeprecationWarning` from `ragas` during evaluation if clean CLI output is desired.

### Pitfall 2: `ContextPrecision` vs `LLMContextPrecisionWithReference` Metric Key Name
**What goes wrong:** `LLMContextPrecisionWithReference.name` is `"llm_context_precision_with_reference"` (`ragas/metrics/_context_precision.py:94`), whereas `ContextPrecision.name` is `"context_precision"` (`ragas/metrics/_context_precision.py:312`). Hardcoding only one key causes `KeyError` or missing scores when reading `EvaluationResult.scores`.
**How to avoid:** Instantiate `ContextPrecision()` (which subclasses `LLMContextPrecisionWithReference` with `name="context_precision"`) and map metric keys defensively using `metric.name` or alias lookup (`"context_precision"` / `"llm_context_precision_with_reference"`).

### Pitfall 3: `AnswerRelevancy(strictness=3)` Amplifies Gemini Free Tier Requests
**What goes wrong:** `AnswerRelevancy` defaults to `strictness: int = 3` (`ragas/metrics/_answer_relevance.py:94`), causing `LangchainLLMWrapper.agenerate_text` to issue 3 LLM calls per sample (`[prompt] * n` at `ragas/llms/base.py:317`), plus `Faithfulness` (2 calls), `ContextRecall` (1 call), and `ContextPrecision` (up to `k=4` calls) = ~10 judge LLM calls per sample (~120 judge calls per mode for 12 samples).
**How to avoid:** Use `RunConfig(max_workers=1, max_retries=5, max_wait=60)` (D-03), pace modes/samples with `--request-delay`, support `--max-samples` for fast smoke runs, and implement `AVAILABLE_LLM_MODELS` fallback on `429`/`503` quota errors (D-04) plus partial artifact persistence (D-14).

### Pitfall 4: `NaN` Values from Failed Metrics in `EvaluationResult`
**What goes wrong:** With `raise_exceptions=False`, RAGAS records `np.nan` for any sample/metric that failed. Python's `json.dumps()` serializes `float('nan')` as invalid JSON `NaN` unless `allow_nan=False` or sanitized.
**How to avoid:** Explicitly check `val is None or (isinstance(val, float) and math.isnan(val))`, store `None` in the Pydantic model, record an `error` string if a score is `NaN`, and use `json.dumps(..., allow_nan=False)` as a safety check.

### Pitfall 5: `build_rag_chain()` Requires `chat_history` Key
**What goes wrong:** Calling `chain.invoke({"input": q})` without `"chat_history": []` fails in `CONTEXTUALIZE_Q_PROMPT` (`MessagesPlaceholder("chat_history")` at `src/chain.py:63`).
**How to avoid:** Always invoke `chain.invoke({"input": record.user_input, "chat_history": []})` (D-07).

## Code Examples

### Wrapping Vidya LLM & Embeddings for RAGAS 0.4.4 `evaluate()`
```python
# Source: Verified against ragas==0.4.4 (evaluation.py:59-160, llms/base.py:310-360, embeddings/base.py:260-315)
from ragas import EvaluationDataset, SingleTurnSample, evaluate
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import AnswerRelevancy, ContextPrecision, ContextRecall, Faithfulness
from ragas.run_config import RunConfig

from src.chain import get_llm
from src.ingestion import get_embeddings

evaluator_llm = LangchainLLMWrapper(get_llm(model_name=judge_model, temperature=0.0, api_key=api_key))
evaluator_embeddings = LangchainEmbeddingsWrapper(get_embeddings(api_key=api_key))

metrics = [
    Faithfulness(),
    AnswerRelevancy(),
    ContextRecall(),
    ContextPrecision(),
]

run_config = RunConfig(max_workers=1, max_retries=5, max_wait=60, timeout=180)
result = evaluate(
    dataset=EvaluationDataset(samples=samples),
    metrics=metrics,
    llm=evaluator_llm,
    embeddings=evaluator_embeddings,
    run_config=run_config,
    raise_exceptions=False,
    show_progress=True,
    allow_nest_asyncio=False,
)
# result.scores is List[Dict[str, Any]] aligned 1:1 with samples:
# keys: "faithfulness", "answer_relevancy", "context_recall", "context_precision"
```

### Invoking `build_rag_chain()` in Single-Turn Mode
```python
# Source: src/chain.py:169-226
chain = build_rag_chain(
    vectorstore=vectorstore,
    retrieval_k=retrieval_k,
    model_name=model_name,
    api_key=api_key,
    use_hybrid=mode_cfg["use_hybrid"],
    use_reranker=mode_cfg["use_reranker"],
)
output = chain.invoke({"input": record.user_input, "chat_history": []})
answer = output["answer"]
retrieved_docs = output["context"]  # List[Document] with page, chunk_index, relevance_score
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| HuggingFace `Dataset.from_dict({"question": ..., "answer": ..., "contexts": ..., "ground_truth": ...})` | `EvaluationDataset` + `SingleTurnSample(user_input, response, retrieved_contexts, reference, reference_contexts)` | RAGAS v0.2+ (still standard in 0.4.4) | Matches Phase 2's `to_ragas_records()` schema directly |
| `ragas.metrics` singletons (`faithfulness`, `answer_relevancy`) | `ragas.metrics` class instances (`Faithfulness()`, `AnswerRelevancy()`, `ContextRecall()`, `ContextPrecision()`) for `evaluate()` | RAGAS v0.2–0.4 | Required for `evaluate()` + `LangchainLLMWrapper` in `0.4.4`; `ragas.metrics.collections` is v1.0-bound and incompatible with `LangchainLLMWrapper` |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| — | All core technical claims were verified against `ragas==0.4.4` wheel source, `./venv`, and `src/*.py`. | — | — |

## Open Questions (RESOLVED)

1. **Live Gemini Free Tier Quota Budget for Full 3-Mode × 12-Sample Run** — **RESOLVED:** Addressed by D-03, D-04, D-13, and D-14 (`RunConfig(max_workers=1)`, `--request-delay`, `AVAILABLE_LLM_MODELS` fallback, `--max-samples`, and partial artifact persistence).
   - What we know: Full 3-mode run = 36 RAG chain inferences + ~360 RAGAS judge LLM calls (`AnswerRelevancy` strictness=3 + `Faithfulness` + `ContextRecall` + `ContextPrecision`). Free Tier `gemini-2.5-flash` has RPM/RPD limits.
   - Recommendation: Support `--request-delay`, `RunConfig(max_workers=1)`, `AVAILABLE_LLM_MODELS` fallback, and partial artifact persistence (D-14) so even if RPD is hit on a later mode, prior modes/samples are saved cleanly; validate with `--max-samples` first if needed before running full 12-sample baseline.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python (`./venv`) | All modules & tests | ✓ | `3.13.15` | — |
| `langchain` / `langchain-core` / `langchain-google-genai` | Chain & Gemini judge | ✓ | `1.4.7` / `1.7.0` / `4.4.2` | — |
| `ragas` | RAGAS scoring | ✗ (not yet installed in `./venv`) | `0.4.4` available on PyPI (dry-run clean) | Install via `pip install "ragas>=0.4.0,<0.5.0"` after human-verify checkpoint |
| `Partially_Hybrid_PQC_Auth_qa.jsonl` & `.meta.json` | Default eval dataset | ✓ | `12` samples | — |
| `GEMINI_API_KEY` | Live PQC scoring run | Runtime check | — | Offline tests mock `evaluate()` & chain; live run gated by `is_api_key_configured()` |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Standalone Python script (`assert` + `__main__` runner, matching `tests/test_sanity.py` and `tests/test_eval_dataset.py`) |
| Config file | None (not used in repository) |
| Quick run command | `.\venv\Scripts\python.exe tests/test_eval_scoring.py` |
| Full suite command | `.\venv\Scripts\python.exe tests/test_sanity.py; .\venv\Scripts\python.exe tests/test_eval_dataset.py; .\venv\Scripts\python.exe tests/test_eval_scoring.py` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| EVAL-03 | Pre-flight API key / dataset / PDF gating, RAGAS `SingleTurnSample` assembly, mocked `evaluate()` scoring & `NaN`/error handling | unit (offline) | `.\venv\Scripts\python.exe tests/test_eval_scoring.py` | ❌ Wave 0 (`tests/test_eval_scoring.py`) |
| EVAL-04 | 3-mode comparison (`dense_only`, `hybrid_rrf`, `hybrid_reranked`), chunk lineage capture, multi-level aggregations (`mean`/`min`/`max`, deltas vs `dense_only`, per-`question_type`, lowest-scoring), atomic JSON/MD persistence | unit (offline) | `.\venv\Scripts\python.exe tests/test_eval_scoring.py` | ❌ Wave 0 (`tests/test_eval_scoring.py`) |
| EVAL-03, EVAL-04 | Live end-to-end scoring against `Partially_Hybrid_PQC_Auth_qa.jsonl` producing tracked baseline report | live integration | `.\venv\Scripts\python.exe src/eval_scoring.py` | ❌ Wave 0 (`src/eval_scoring.py`) |

### Sampling Rate
- **Per task commit:** `.\venv\Scripts\python.exe tests/test_eval_scoring.py`
- **Per wave merge:** Full offline suite (`test_sanity.py`, `test_eval_dataset.py`, `test_eval_scoring.py`)
- **Phase gate:** Full offline suite green + live PQC scoring validation run producing tracked baseline in `data/eval_results/` before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `pip install "ragas>=0.4.0,<0.5.0"` in `./venv` (gated by `[SUS]` human-verify checkpoint)
- [ ] `tests/test_eval_scoring.py` — offline test suite covering EVAL-03 and EVAL-04 with mocked `evaluate()`, `build_rag_chain()`, and `VectorStore` stubs

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | Single-tenant API key via `src/config.py` |
| V3 Session Management | no | CLI batch runner, no sessions |
| V4 Access Control | no | Local CLI / filesystem only |
| V5 Input Validation | yes | Pydantic `QASampleRecord` validation (`load_qa_dataset`), CLI arg validation (`--modes`, `--max-samples`, `--k`), `Path.exists()` checks |
| V6 Cryptography | no | No custom crypto |

### Known Threat Patterns for Python CLI + Eval Artifacts
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Secret leakage into git-tracked eval reports | Information Disclosure | Never embed `api_key` / `GEMINI_API_KEY` / `GOOGLE_API_KEY` in `EvalReport` JSON or Markdown; sanitize error strings if needed |
| Partial/corrupt eval artifacts on crash | Tampering / Integrity | Use `_atomic_write_text()` (`NamedTemporaryFile` + `os.replace`) and `allow_nan=False` in `json.dumps` |
| Accidental commit of `data/eval_chroma_db/` | Information Disclosure | Add `data/eval_chroma_db/` to `.gitignore` (D-05) |

## Sources

### Primary (HIGH confidence)
- `ragas==0.4.4` wheel source (`ragas/evaluation.py`, `ragas/metrics/__init__.py`, `ragas/metrics/collections/__init__.py`, `ragas/metrics/collections/base.py`, `ragas/metrics/_faithfulness.py`, `ragas/metrics/_answer_relevance.py`, `ragas/metrics/_context_recall.py`, `ragas/metrics/_context_precision.py`, `ragas/run_config.py`, `ragas/llms/base.py`, `ragas/embeddings/base.py`, `ragas/dataset_schema.py`) — inspected directly
- `./venv` package inspection (`pip show`, `pip index versions ragas`, `pip install --dry-run ragas`)
- Vidya repository files (`src/config.py`, `src/chain.py`, `src/ingestion.py`, `src/eval_dataset.py`, `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json`, `tests/test_eval_dataset.py`)

### Secondary (MEDIUM confidence)
- [docs.ragas.io](https://docs.ragas.io) via WebSearch — `EvaluationDataset`, `SingleTurnSample`, `RunConfig`, `LangchainLLMWrapper`, `LangchainEmbeddingsWrapper`

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — `ragas==0.4.4` dry-run resolution and wheel API verified directly against `./venv`
- Architecture: HIGH — all integration points (`src/config.py`, `src/chain.py`, `src/ingestion.py`, `src/eval_dataset.py`) read directly
- Pitfalls: HIGH — `ragas.metrics` vs `collections` incompatibility and metric `.name` keys verified in `ragas==0.4.4` source

**Research date:** 2026-12-07
**Valid until:** 2027-01-06 (30 days; `ragas` 0.4.x stable until v1.0 removes deprecated `evaluate()`)
