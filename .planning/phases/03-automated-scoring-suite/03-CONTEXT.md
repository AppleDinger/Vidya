# Phase 3: Automated Scoring Suite - Context

**Gathered:** 2026-12-07
**Status:** Ready for planning

<domain>
## Phase Boundary

Empirically evaluate Vidya's retrieval and Gemini synthesis pipeline over the Phase 2 synthetic QA dataset (`data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`) using RAGAS *Faithfulness*, *Answer Relevance*, *Context Recall*, and *Context Precision*, producing per-question diagnostic scores and aggregate summaries supporting cross-mode comparison across `dense_only`, `hybrid_rrf`, and `hybrid_reranked` retrieval configurations (`EVAL-03`, `EVAL-04`).

Automated CI threshold enforcement, regression pass/fail gates, and CI workflow integration belong to Phase 4 (`EVAL-05`, `EVAL-06`).

</domain>

<decisions>
## Implementation Decisions

### RAGAS Judge & Dependencies
- **D-01:** Add the official `ragas` library to `requirements.txt` and wrap Vidya's Gemini LLM and embedding models via RAGAS's LangChain adapters to compute standard *Faithfulness*, *Answer Relevance*, *Context Recall*, and *Context Precision* scores — **Reversibility:** `costly` — replacing `ragas` later requires rewriting judge adapters, metric invocation, and `requirements.txt`.
- **D-02:** Use the 4 reference-grounded RAGAS metric variants aligned with Phase 2's `to_ragas_records()` schema (`user_input`, `reference`, `reference_contexts`, plus runtime `response` and `retrieved_contexts`), and verify scoring and aggregation offline in `tests/test_eval_scoring.py` using mocked `evaluate()` / LLM / embedding stubs.
- **D-03:** Configure RAGAS execution for sequential / low-concurrency Free Tier safety (`RunConfig(max_workers=1)`) paired with Vidya's existing rate-limit pacing and exponential backoff retries on transient `429`/`500`/`503`/`RESOURCE_EXHAUSTED` errors.
- **D-04:** Power the RAGAS judge evaluator with `DEFAULT_LLM_MODEL` (`gemini-2.5-flash`, `temperature=0.0`) and `DEFAULT_EMBEDDING_MODEL` (`models/gemini-embedding-001`) from `src/config.py`, supporting an optional `--judge-model` CLI override and `AVAILABLE_LLM_MODELS` quota fallback on `429`/`503`.

### Vectorstore & Mode Execution
- **D-05:** Evaluate against an isolated, cached ChromaDB vectorstore directory (`data/eval_chroma_db/`, added to `.gitignore`) built from the dataset's source PDF via `src/ingestion.py` so scoring never pollutes or depends on interactive UI uploads in `data/chroma_db/`. Reuse the cached index across runs when PDF/chunk metadata match, support `--rebuild-index` to force re-ingestion, and support `--chroma-dir` to target a custom vectorstore.
- **D-06:** Execute all three retrieval configurations in a single comparison pass by default — `dense_only` (`use_hybrid=False, use_reranker=False`), `hybrid_rrf` (`use_hybrid=True, use_reranker=False`), and `hybrid_reranked` (`use_hybrid=True, use_reranker=True`) — with `--modes` CLI filtering to run any subset.
- **D-07:** Invoke Vidya's actual `build_rag_chain()` runnable from `src/chain.py` in single-turn mode (`chat_history=[]`) using `src/config.py` retrieval defaults (`DEFAULT_RETRIEVAL_K`, `DEFAULT_HYBRID_CANDIDATES_K`, `DEFAULT_DENSE_WEIGHT`, `DEFAULT_SPARSE_WEIGHT`, `DEFAULT_RERANKER_MODEL`), reading `source_pdf`, `chunk_size`, and `chunk_overlap` from the sibling `.meta.json` manifest when present (overridable via `--pdf` and `--k`).

### Diagnostic Artifacts & Reports
- **D-08:** Persist both a structured JSON evaluation report (machine-readable schema for Phase 4 regression benchmarking) and a human-readable Markdown comparison summary under a centralized `EVAL_RESULTS_DIR` (`data/eval_results/`) defined in `src/config.py`, using atomic file writes (`os.replace`).
- **D-09:** Record a full audit payload per evaluated sample and retrieval mode: `sample_id`, `question_type`, `user_input`, `reference`, `generated_answer`, retrieved chunk lineage (`page`, `chunk_index`, `relevance_score`), all 4 metric scores, latency (`ms`), and per-sample/metric `error` details.
- **D-10:** Include multi-level summary aggregations in the JSON and Markdown outputs: per-mode aggregate scores (`mean`, `min`, `max`, valid/failed counts), deltas vs. the `dense_only` baseline, per-`question_type` score breakdowns (`single_hop_factual`, `multi_context_reasoning`, `technical_definition`), and highlighted lowest-scoring samples for debugging.
- **D-11:** Track the validated baseline evaluation report for `Partially_Hybrid_PQC_Auth` in git (free of secrets/API keys) so Phase 4 and reviewers can inspect real baseline scores, while supporting `--output` for custom ad-hoc runs.

### CLI Ergonomics & Partial Failures
- **D-12:** Implement scoring in a dedicated `src/eval_scoring.py` module (mirroring `src/eval_dataset.py` and adhering to `ARCHITECTURE.md` DAG boundaries) exporting typed Pydantic models and reusable Python entry points (`run_evaluation()`, mode-scoring and report-saving helpers for Phase 4) plus a `main(argv)` CLI (`python -m src.eval_scoring` / `python src/eval_scoring.py`).
- **D-13:** Provide ergonomic CLI flags including `--dataset` (defaulting to `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`), `--modes`, `--max-samples`, `--output`, `--request-delay`, `--judge-model`, `--k`, `--pdf`, `--chroma-dir`, and `--rebuild-index`.
- **D-14:** Handle mid-run sample or metric failures gracefully: record `None` (`null` in JSON) plus an `error` string for failed samples or `NaN` RAGAS scores, compute aggregates over valid non-null scores, and still persist partial diagnostic artifacts so quota exhaustion does not discard prior work.
- **D-15:** Gate all GenAI calls with `is_api_key_configured()` before running; exit non-zero (`1`) on pre-flight errors (missing key, missing dataset/PDF) or if zero valid scores are produced, exit `0` when diagnostics succeed (leaving metric threshold pass/fail gates to Phase 4), and execute a live PQC scoring validation run during Phase 3 verification.

### Carried Forward Architectural & Governance Invariants
- **D-16:** Preserve Vidya's zero-hallucination mandate (`temperature=0.0`), centralized `src/config.py` constants, strict `src/` layer boundaries, Windows-safe `pathlib.Path` / ChromaDB SQLite handling, PEP 8 + type annotations + Google/Sphinx docstrings, and offline script-style unit testing (`tests/test_*.py` with plain `assert` and `__main__` runner).

### the agent's Discretion
- Exact internal `ragas` version pin (`ragas>=...` in `requirements.txt`) compatible with Python 3.13 + `langchain>=1.x`, exact Pydantic model field names beyond required lineage/scores, exact Markdown formatting, and exact default output filenames under `data/eval_results/`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project & Codebase Standards
- `.planning/PROJECT.md` — Project mission, zero-hallucination mandate, and key architectural decisions
- `.planning/codebase/CONVENTIONS.md` — Naming, formatting, typing, docstrings, import order, error handling, and logging conventions
- `.planning/codebase/ARCHITECTURE.md` — Strict layer DAG (`src/eval_scoring.py` → `src/chain.py` → `src/ingestion.py` → `src/config.py`), Windows SQLite file locking rules
- `.planning/codebase/TESTING.md` — Standalone offline `tests/test_*.py` script pattern using plain `assert` and inline stubs
- `.planning/phases/02-synthetic-qa-dataset-generation/02-CONTEXT.md` — Phase 2 decisions and conventions carried forward

### Requirements & Roadmap
- `.planning/REQUIREMENTS.md` — `EVAL-03` and `EVAL-04` acceptance criteria
- `.planning/ROADMAP.md` — Phase 3 goal, dependencies, and success criteria

### Upstream Phase 2 Implementation
- `src/eval_dataset.py` — `QASampleRecord`, `load_qa_dataset()`, `to_ragas_records()`, `_atomic_write_text()`, and Free Tier rate-limit retry patterns
- `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json` — Dataset manifest providing `source_pdf`, `chunk_size`, and `chunk_overlap`

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/config.py`: `DATA_DIR`, `EVAL_DATASETS_DIR`, `DEFAULT_LLM_MODEL`, `AVAILABLE_LLM_MODELS`, `DEFAULT_EMBEDDING_MODEL`, `DEFAULT_TEMPERATURE = 0.0`, `DEFAULT_RETRIEVAL_K = 4`, `DEFAULT_HYBRID_CANDIDATES_K = 10`, `DEFAULT_DENSE_WEIGHT = 0.5`, `DEFAULT_SPARSE_WEIGHT = 0.5`, `DEFAULT_RERANKER_MODEL`, `is_api_key_configured()`, `get_active_api_key()`.
- `src/ingestion.py`: `load_pdf()`, `chunk_documents()`, `get_embeddings()`, `create_or_update_vectorstore()`, `get_vectorstore()`, `clear_vectorstore()` (with Windows SQLite `PermissionError` handling).
- `src/chain.py`: `get_llm()`, `build_hybrid_retriever()`, `build_rag_chain()` supporting `use_hybrid` and `use_reranker` flags and returning `{"answer": str, "context": List[Document]}` with `relevance_score` metadata from `FlashrankRerank`.
- `src/eval_dataset.py`: `load_qa_dataset()`, `to_ragas_records()`, `_atomic_write_text()`, `_TRANSIENT_ERROR_TOKENS`, and retry/delay helpers.

### Integration Points
- `requirements.txt`: Add `ragas` dependency compatible with installed `langchain` `1.4.7` / `langchain-core` `1.7.0` / Python `3.13.15`.
- `src/config.py`: Add `EVAL_RESULTS_DIR`, `EVAL_CHROMA_DIR`, and Phase 3 scoring defaults (`DEFAULT_EVAL_MAX_WORKERS = 1`, retrieval mode definitions, etc.).
- `.gitignore`: Add `data/eval_chroma_db/` so the isolated eval vectorstore is never committed.
- `tests/test_eval_scoring.py`: Offline unit/integration verification using mocked RAGAS `evaluate()` and duck-typed `VectorStore`/`LLM` stubs.

</code_context>

<specifics>
## Specific Ideas

- Primary evaluation target: `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` (12 synthetic QA samples generated in Phase 2 from `assets/Partially_Hybrid_PQC_Auth.pdf`).
- Mode comparison matrix:
  1. `dense_only`: `use_hybrid=False, use_reranker=False`
  2. `hybrid_rrf`: `use_hybrid=True, use_reranker=False`
  3. `hybrid_reranked`: `use_hybrid=True, use_reranker=True`
- Downstream readiness: Phase 4 (`Regression Benchmarking`) will import `src/eval_scoring.py` models/functions and consume the structured JSON report produced in `data/eval_results/`.

</specifics>

<deferred>
## Deferred Ideas

- Configurable minimum RAGAS metric threshold enforcement and CI pass/fail exit codes (`EVAL-05`, `EVAL-06`) — Phase 4
- Streamlit Cloud deployment & Docker containerization (`v0.6`) and portfolio demo video (`v0.7`)

</deferred>

---

*Phase: 03-automated-scoring-suite*
*Context gathered: 2026-12-07*
