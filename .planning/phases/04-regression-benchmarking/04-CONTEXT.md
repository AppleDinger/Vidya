# Phase 04: Regression Benchmarking - Context

**Gathered:** 2026-12-08
**Status:** Ready for planning

<domain>
## Phase Boundary

Establish a CI-integrated regression benchmark harness (`EVAL-05`, `EVAL-06`) that compares RAGAS scores against configurable baseline thresholds, exits non-zero on regression, executes deterministic offline structural and threshold checks cleanly without leaking secrets (while supporting manual live evaluation runs when `GEMINI_API_KEY` is configured), and documents benchmark results and threshold rules for repeatable use prior to `v0.6` deployment.

Cloud deployment/containerization (`v0.6`) and portfolio demonstration assets (`v0.7`) are out of scope.

</domain>

<decisions>
## Implementation Decisions

### CI/CD Workflow Integration
- **D-01:** Add a GitHub Actions workflow under `.github/workflows/` (e.g., `.github/workflows/eval_ci.yml`) to automate offline validation on `push` and `pull_request`.
- **D-02:** On every `push` and `pull_request` (without requiring `GEMINI_API_KEY`), run the full offline test suite (`tests/test_sanity.py`, `tests/test_eval_dataset.py`, `tests/test_eval_scoring.py`, and new Phase 4 benchmark tests) plus the benchmark CLI threshold check against the tracked baseline report `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json`.
- **D-03:** Trigger live Gemini RAGAS evaluation + threshold gating in GitHub Actions via manual `workflow_dispatch` only (with optional input overrides), preserving Free Tier Gemini quota while allowing maintainers to run live regression checks on demand when `secrets.GEMINI_API_KEY` is configured.
- **D-04:** Configure the GitHub Actions workflow with `pip` dependency caching, secret-presence guarding on the live `workflow_dispatch` job (never printing or committing secrets), and workflow artifact upload for generated benchmark JSON/Markdown reports.

### Benchmark Outputs & Documentation
- **D-05:** Persist both a machine-readable JSON benchmark report and a human-readable Markdown summary in `EVAL_RESULTS_DIR` (`data/eval_results/`) using atomic UTF-8 writes (`_atomic_write_text` / `os.replace`, `allow_nan=False`), mirroring `src/eval_scoring.py`.
- **D-06:** Format the Markdown benchmark summary with a top-level `PASS`/`FAIL` verdict banner followed by a per-mode comparison table showing `Mode`, `Metric`, `Actual`, `Threshold`, `Baseline`, `Delta`, and `Status` (`PASS`/`FAIL`), highlighting any failed or missing metrics.
- **D-07:** Track the validated PQC benchmark JSON and Markdown reports in git under `data/eval_results/` (free of secrets) as an auditable pre-`v0.6` reference baseline, while supporting `--output` for ad-hoc or CI runs.
- **D-08:** Document benchmark threshold rules, CLI usage, and CI/CD workflow instructions in a new `Evaluation & Regression Benchmarking` section of `README.md`, and synchronize `SRS.md` and `CHANGELOG.md` per `GEMINI.md`.

### Carried Forward Architectural & Governance Invariants
- **D-09:** Preserve Vidya's zero-hallucination mandate (`DEFAULT_TEMPERATURE = 0.0`), centralized `src/config.py` constants (for default thresholds, baseline paths, and benchmark output filenames), strict `src/` DAG boundaries, `is_api_key_configured()` gating, secret redaction in logs/reports, and standalone `tests/test_*.py` script-style offline tests using plain `assert` and `__main__` runners.

### the agent's Discretion
- Threshold policy details: exact default minimum RAGAS metric thresholds in `src/config.py` (calibrated against the Phase 3 PQC baseline in `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json`), whether thresholds support per-mode vs. primary-mode (`hybrid_reranked`) gating and optional JSON/CLI overrides, and relative-drop tolerance vs. absolute floors.
- Harness execution & failure handling: exact module/CLI design (e.g., `src/eval_benchmark.py`), supporting both offline validation of an existing `EvalReport` JSON and optional live `run_evaluation()` invocation, and how `null`/failed sample counts (e.g., transient quota errors) are gated.
- Exact GitHub Actions workflow filename, Python version matrix, and default benchmark output filenames under `data/eval_results/`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project & Codebase Standards
- `.planning/PROJECT.md` — Project mission, zero-hallucination constraints, and key architectural decisions
- `.planning/codebase/CONVENTIONS.md` — Naming, formatting, typing, docstrings, import order, error handling, and logging conventions
- `.planning/codebase/ARCHITECTURE.md` — Strict layer DAG and Windows SQLite file locking rules
- `.planning/codebase/TESTING.md` — Standalone offline `tests/test_*.py` script pattern using plain `assert` and inline stubs
- `GEMINI.md` — Core engineering constraints and mandatory `CHANGELOG.md` + `SRS.md` phase/milestone documentation sync rules

### Requirements & Roadmap
- `.planning/REQUIREMENTS.md` — `EVAL-05` and `EVAL-06` acceptance criteria
- `.planning/ROADMAP.md` — Phase 4 goal, dependencies, and success criteria

### Upstream Phase 2 & Phase 3 Artifacts
- `.planning/phases/02-synthetic-qa-dataset-generation/02-CONTEXT.md` — Phase 2 decisions and conventions carried forward
- `.planning/phases/03-automated-scoring-suite/03-CONTEXT.md` — Phase 3 decisions and `EvalReport` design
- `src/eval_scoring.py` — `EvalReport`, `ModeAggregateSummary`, `MetricAggregateStats`, `run_evaluation()`, `_redact_secrets()`, and atomic report writing
- `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json` — Tracked Phase 3 baseline JSON report
- `data/eval_results/Partially_Hybrid_PQC_Auth_eval_summary.md` — Tracked Phase 3 baseline Markdown summary

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/config.py`: Centralized `BASE_DIR`, `DATA_DIR`, `EVAL_RESULTS_DIR`, `EVAL_DATASETS_DIR`, `DEFAULT_LLM_MODEL`, `DEFAULT_EMBEDDING_MODEL`, `DEFAULT_TEMPERATURE = 0.0`, `is_api_key_configured()`, `get_active_api_key()`.
- `src/eval_dataset.py`: `_atomic_write_text()` for atomic UTF-8 file persistence.
- `src/eval_scoring.py`: `EvalReport` Pydantic model (for loading/validating Phase 3 JSON reports), `run_evaluation()` (for optional live re-scoring), `_redact_secrets()`.
- `tests/test_sanity.py`, `tests/test_eval_dataset.py`, `tests/test_eval_scoring.py`: Existing offline test scripts using plain `assert` and `__main__`.

### Integration Points
- `src/config.py`: Add centralized Phase 4 default threshold constants, baseline report path, and benchmark output filenames.
- `src/eval_benchmark.py` (or equivalent module under `src/`): Regression benchmark harness consuming `EvalReport` JSON (or invoking `run_evaluation()`), enforcing thresholds, writing JSON/Markdown benchmark reports, and returning exit code `0`/`1`.
- `.github/workflows/`: New GitHub Actions CI workflow running offline tests + baseline threshold check on push/PR, plus manual `workflow_dispatch` live evaluation.
- `README.md`, `SRS.md`, `CHANGELOG.md`: Document threshold rules, repeatable CLI/CI instructions, and phase completion sync.

</code_context>

<specifics>
## Specific Ideas

- Tracked Phase 3 baseline scores (`data/eval_results/Partially_Hybrid_PQC_Auth_eval_summary.md`):
  - `dense_only`: Faithfulness `0.9167`, Answer Relevancy `0.7918`, Context Recall `0.8333`, Context Precision `0.6181` (`48 / 0` valid/failed)
  - `hybrid_rrf`: Faithfulness `1.0000`, Answer Relevancy `0.8646`, Context Recall `0.9167`, Context Precision `0.7060` (`48 / 0` valid/failed)
  - `hybrid_reranked`: Faithfulness `0.9722`, Answer Relevancy `0.8794`, Context Recall `0.9545`, Context Precision `0.7955` (`45 / 3` valid/failed)
- Offline CI must pass cleanly with zero API keys configured and must never leak `.env` or `GEMINI_API_KEY`.

</specifics>

<deferred>
## Deferred Ideas

- Cloud Deployment & Containerization (`v0.6`: `DEPLOY-01`, `DEPLOY-02`)
- Portfolio Demonstration Asset (`v0.7`: `PORT-01`, `PORT-02`)

</deferred>

---

*Phase: 04-Regression Benchmarking*
*Context gathered: 2026-12-08*
