---
phase: 02-synthetic-qa-dataset-generation
plan: 01
subsystem: evaluation
tags: [synthetic-qa, gemini, pydantic, jsonl, ragas, rate-limit]

# Dependency graph
requires:
  - phase: 01-hybrid-search-reranking
    provides: "PDF ingestion (load_pdf, chunk_documents), deterministic Gemini client (get_llm), and centralized config (src/config.py)"
provides:
  - "Deterministic synthetic QA dataset generator and CLI (src/eval_dataset.py)"
  - "Centralized Phase 2 dataset directory (EVAL_DATASETS_DIR) and generation/rate-limit defaults in src/config.py"
  - "Offline unit test suite covering EVAL-01 and EVAL-02 contracts (tests/test_eval_dataset.py)"
  - "Validated 12-sample smoke dataset with 1-indexed page/chunk lineage (data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl + .meta.json)"
affects: [03-automated-scoring-suite, 04-regression-benchmarking]

# Actuals (#2632) & Measured Commit Ledger (#3968)
actuals:
  tokens: 20097
  tasks: 3
  commits: 4
commits: 4
plan_head_before: edfaea7790f1a7557e00f9a3f6d29082761a75f1
plan_head_after: ae5aa0fa13a4a24464cf3f27c9273262f9b7b7e3

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Structured Gemini generation via ChatGoogleGenerativeAI.with_structured_output(GeneratedQAItem, method='json_schema') at temperature=0.0"
    - "RAGAS SingleTurnSample projection (to_ragas_records) decoupling evaluation schema from persisted Vidya lineage"
    - "Atomic UTF-8 JSONL + .meta.json writes via target-dir NamedTemporaryFile + os.replace"
    - "Page-stratified deterministic chunk sampling with bibliography/low-signal filtering and PerDay model rotation"

key-files:
  created:
    - src/eval_dataset.py
    - tests/test_eval_dataset.py
    - data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl
    - data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json
  modified:
    - src/config.py

key-decisions:
  - "Used direct structured Gemini generation over src/ingestion.py chunks instead of ragas.testset.TestsetGenerator to preserve 1-indexed page/chunk lineage, survive Gemini Free Tier quotas, and avoid installing unvetted Phase 3 dependencies."
  - "Persisted full auditable Vidya lineage fields alongside RAGAS SingleTurnSample fields in UTF-8 JSONL while providing to_ragas_records() projection for Phase 3 strict schema compatibility."
  - "Kept generated data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl and .meta.json committed as the reproducible baseline artifact for Phases 3 and 4."

patterns-established:
  - "API Key Gate Pattern: All Gemini endpoints call _ensure_active_api_key() / is_api_key_configured() before client initialization and strip credential keys from persisted manifests."
  - "Rate-Limit Resilience Pattern: Sequential inter-request pacing, bounded exponential backoff on transient 429/500/503 errors, and immediate model rotation across AVAILABLE_LLM_MODELS on PerDay/RequestsPerDay exhaustion."

requirements-completed:
  - EVAL-01
  - EVAL-02

# Coverage metadata (#1602)
coverage:
  - id: D1
    description: "Centralized Phase 2 dataset directory (EVAL_DATASETS_DIR) and generation/rate-limit defaults in src/config.py"
    requirement: EVAL-01
    verification:
      - kind: unit
        ref: "tests/test_eval_dataset.py#test_config_eval_defaults"
        status: pass
    human_judgment: false
  - id: D2
    description: "Deterministic grounded QA generation at temperature=0.0 with API key gating, page-stratified multi-context sampling, bibliography filtering, and Gemini rate-limit/PerDay model fallback"
    requirement: EVAL-01
    verification:
      - kind: unit
        ref: "tests/test_eval_dataset.py#test_missing_api_key_raises_without_llm"
        status: pass
      - kind: unit
        ref: "tests/test_eval_dataset.py#test_stratified_sampling_determinism_and_multicontext"
        status: pass
      - kind: unit
        ref: "tests/test_eval_dataset.py#test_low_signal_filtering_and_empty_single_chunk_guards"
        status: pass
      - kind: unit
        ref: "tests/test_eval_dataset.py#test_resilient_invocation_retry_and_perday_model_fallback"
        status: pass
    human_judgment: false
  - id: D3
    description: "Atomic UTF-8 JSONL + .meta.json persistence with verbatim reference_contexts, 1-indexed page/chunk lineage, zero secret leakage, and RAGAS projection"
    requirement: EVAL-02
    verification:
      - kind: unit
        ref: "tests/test_eval_dataset.py#test_single_hop_tracer_end_to_end_and_jsonl_roundtrip"
        status: pass
      - kind: unit
        ref: "tests/test_eval_dataset.py#test_ragas_projection_strips_extra_fields"
        status: pass
      - kind: unit
        ref: "tests/test_eval_dataset.py#test_idempotency_atomic_write_utf8_and_secret_hygiene"
        status: pass
    human_judgment: false
  - id: D4
    description: "Live 12-sample synthetic QA dataset generated from assets/Partially_Hybrid_PQC_Auth.pdf (seed=42) with balanced question types, 1-indexed pages in 1..20, and semantic grounding quality"
    requirement: EVAL-01
    verification:
      - kind: integration
        ref: "./venv/Scripts/python.exe -m src.eval_dataset --pdf assets/Partially_Hybrid_PQC_Auth.pdf --num-samples 12 --seed 42"
        status: pass
    human_judgment: true
    rationale: "Semantic quality and conceptual diversity of the live Gemini-generated questions/answers across PQC topics require human spot-check during /gsd-verify-work (per unresolved edge probe in 02-01-PLAN.md)."

# Metrics
duration: 8min
completed: 2026-12-06
status: complete
---

# Phase 2 Plan 01: Synthetic QA Dataset Generation Summary

**Deterministic, strictly grounded synthetic QA generator (`src/eval_dataset.py`) with page-stratified multi-context sampling, Gemini Free Tier rate-limit fallback, atomic UTF-8 JSONL/`.meta.json` persistence, and a validated 12-sample PQC benchmark dataset**

## Performance

- **Duration:** 8 min
- **Started:** 2026-12-06T00:32:01Z
- **Completed:** 2026-12-06T00:39:38Z
- **Tasks:** 3
- **Files modified:** 5

## Accomplishments

- Extended `src/config.py` with `EVAL_DATASETS_DIR` (`data/eval_datasets`) and Phase 2 generation/rate-limit defaults (`DEFAULT_EVAL_NUM_SAMPLES=12`, `DEFAULT_EVAL_SEED=42`, `DEFAULT_EVAL_MIN_CHUNK_CHARS=150`, `DEFAULT_EVAL_REQUEST_DELAY_SECONDS=6.5`, `DEFAULT_EVAL_MAX_RETRIES=3`, `DEFAULT_EVAL_SCHEMA_VERSION="1.0"`).
- Implemented `src/eval_dataset.py` delegating PDF loading and 1-indexed page/chunk metadata to `src.ingestion`, instantiating `gemini-2.5-flash` at `temperature=0.0` via `src.chain.get_llm`, enforcing `is_api_key_configured()` gating, filtering low-signal/bibliography chunks, stratifying single-hop/definition/multi-context groups deterministically, rotating across `AVAILABLE_LLM_MODELS` on `PerDay` limits, persisting atomically via temp file + `os.replace`, and exposing `to_ragas_records()` + `python -m src.eval_dataset`.
- Built offline test suite `tests/test_eval_dataset.py` (8 tests covering config defaults, API key gating, tracer round-trip, RAGAS projection, stratified multi-context determinism, bibliography/empty/single-chunk guards, `429`/`503` retry & `PerDay` fallback, idempotency, atomic failure cleanup, UTF-8/POSIX encoding, and zero secret leakage) and verified both `tests/test_eval_dataset.py` and `tests/test_sanity.py` exit 0.
- Executed live smoke generation against `assets/Partially_Hybrid_PQC_Auth.pdf` (165 chunks across 20 pages), producing 12 grounded QA pairs (`4` `single_hop_factual`, `4` `technical_definition`, `4` `multi_context_reasoning`) spanning pages `5..20` in `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` and `.meta.json` with zero secret leakage.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end single-hop synthetic QA tracer** - `e4fa208` (feat)
2. **Task 2 (RED): Failing tests for stratified sampling, filtering, resilience, and edge guards** - `cae8a47` (test)
3. **Task 2 (GREEN): Page-stratified sampling, bibliography filtering, and Gemini rate-limit resilience** - `7755566` (feat)
4. **Task 3: Generate and validate 12-sample PQC synthetic QA dataset** - `ae5aa0f` (feat)

## Files Created/Modified

- `src/config.py` - Added `EVAL_DATASETS_DIR` and Phase 2 `DEFAULT_EVAL_*` constants.
- `src/eval_dataset.py` - Created synthetic QA generator, sampler, rate-limit wrapper, JSONL/`.meta.json` serializer, RAGAS projection helper, and CLI entrypoint.
- `tests/test_eval_dataset.py` - Created 8-test offline verification suite matching `tests/test_sanity.py` runner style.
- `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` - Generated 12-sample grounded synthetic QA dataset from `assets/Partially_Hybrid_PQC_Auth.pdf`.
- `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json` - Generated reproducibility manifest (`seed=42`, `schema_version="1.0"`, `total_chunks_extracted=165`).

## Decisions Made

- Used direct structured Gemini synthesis (`ChatGoogleGenerativeAI.with_structured_output(GeneratedQAItem, method="json_schema")` at `temperature=0.0`) over `src/ingestion.py` chunks rather than `ragas.testset.TestsetGenerator`, keeping Phase 2 dependency-free while preserving 1-indexed page/chunk lineage and surviving Gemini Free Tier RPM/RPD limits.
- Persisted full Vidya lineage fields alongside RAGAS `SingleTurnSample` fields in UTF-8 JSONL and provided `to_ragas_records()` to strip non-RAGAS fields cleanly for Phase 3.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required (`GEMINI_API_KEY` was already configured in `.env` and zero new PyPI packages were introduced).

## Next Phase Readiness

- Phase 2 artifacts (`src/eval_dataset.py`, `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`, `to_ragas_records()`) are ready for Phase 3 (`Automated Scoring Suite`).
- Phase 3 will evaluate RAGAS installation (`ragas` was deferred behind a `checkpoint:human-verify` gate in `02-RESEARCH.md`).

## Self-Check: PASSED

- Verified created/modified files exist on disk (`src/config.py`, `src/eval_dataset.py`, `tests/test_eval_dataset.py`, `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`, `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json`).
- Verified all 4 task commits (`e4fa208`, `cae8a47`, `7755566`, `ae5aa0f`) are ancestors of `HEAD`.

---
*Phase: 02-synthetic-qa-dataset-generation*
*Completed: 2026-12-06*
