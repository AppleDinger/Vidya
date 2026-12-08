---
phase: 04-regression-benchmarking
plan: 01
subsystem: evaluation
tags: [ragas, pydantic, regression-benchmark, cli, offline-testing]

requires:
  - phase: 03-automated-scoring-suite
    provides: EvalReport Pydantic schema, METRIC_NAMES, run_evaluation(), _redact_secrets(), _sanitize_score(), and tracked PQC baseline EvalReport JSON
provides:
  - Centralized Phase 4 per-mode thresholds (DEFAULT_EVAL_THRESHOLDS), max regression delta (0.05), min valid ratio (0.75), and baseline/benchmark report paths in src/config.py
  - Pydantic-validated regression benchmark harness and CLI (src/eval_benchmark.py) with floor, delta, and valid-ratio gating, atomic strict-JSON/Markdown reporting, and --live API-key-gated delegation
  - Standalone offline unit and CLI integration test suite (tests/test_eval_benchmark.py) covering EVAL-05
affects:
  - 04-02 (CI/CD workflow, tracked benchmark artifacts, and documentation sync)

actuals:
  tokens: 9366
  tasks: 2
  commits: 2
  plan_head_before: 1b5dd9c25daf02e46ef902e7b94d4d0b08cdfd39
  plan_head_after: 95ecb4cc790ee98fecc0f70c1b04bc6b2fd1a224

tech-stack:
  added: []
  patterns:
    - "Per-mode calibrated threshold floors + relative-drop delta + min_valid_ratio gating"
    - "Strict allow_nan=False atomic JSON + 7-column Markdown benchmark summary"
    - "Secret redaction on all CLI error outputs via _redact_secrets()"

key-files:
  created:
    - src/eval_benchmark.py
    - tests/test_eval_benchmark.py
  modified:
    - src/config.py

key-decisions:
  - "Calibrated per-mode DEFAULT_EVAL_THRESHOLDS against Phase 3 PQC baseline so dense_only, hybrid_rrf, and hybrid_reranked each enforce realistic floors"
  - "Gated metric validity using valid_ratio >= 0.75 (DEFAULT_EVAL_MIN_VALID_RATIO) instead of failing on failed_count > 0 so transient single-sample Free Tier skips (11/12) pass while total failures (0/12) fail"

patterns-established:
  - "BenchmarkReport & BenchmarkCheckRecord Pydantic v2 schemas for machine-readable CI gating"
  - "Floor-only mode via --baseline none vs baseline-delta comparison mode"

requirements-completed:
  - EVAL-05

coverage:
  - id: D1
    description: "Centralized Phase 4 per-mode thresholds, max regression delta, min valid ratio, and baseline/benchmark paths in src/config.py"
    requirement: "EVAL-05"
    verification:
      - kind: unit
        ref: "tests/test_eval_benchmark.py#test_config_constants"
        status: pass
    human_judgment: false
  - id: D2
    description: "Regression benchmark harness and CLI (src/eval_benchmark.py) enforcing floors, delta, and valid_ratio with atomic strict-JSON and 7-column Markdown output"
    requirement: "EVAL-05"
    verification:
      - kind: integration
        ref: "tests/test_eval_benchmark.py#test_tracer_baseline_passes"
        status: pass
      - kind: integration
        ref: "tests/test_eval_benchmark.py#test_tracer_regression_fails"
        status: pass
      - kind: unit
        ref: "tests/test_eval_benchmark.py#test_thresholds_override_and_validation"
        status: pass
      - kind: integration
        ref: "tests/test_eval_benchmark.py#test_modes_filtering_and_unknown_mode"
        status: pass
      - kind: integration
        ref: "tests/test_eval_benchmark.py#test_relative_drop_regression_fails"
        status: pass
      - kind: integration
        ref: "tests/test_eval_benchmark.py#test_valid_ratio_gating"
        status: pass
      - kind: integration
        ref: "tests/test_eval_benchmark.py#test_cli_bounds_and_floor_only_baseline"
        status: pass
      - kind: unit
        ref: "tests/test_eval_benchmark.py#test_live_gating_and_secret_redaction"
        status: pass
    human_judgment: false

duration: 6min
completed: 2026-12-08
status: complete
---

# Phase 04 Plan 01: Regression Benchmark Harness Summary

**Calibrated per-mode RAGAS regression benchmark harness (`src/eval_benchmark.py`), centralized Phase 4 threshold/path constants (`src/config.py`), and 9-test offline verification suite (`tests/test_eval_benchmark.py`)**

## Performance

- **Duration:** 6 min
- **Started:** 2026-12-08T18:02:07Z
- **Completed:** 2026-12-08T18:08:00Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- Added `DEFAULT_EVAL_BASELINE_REPORT_PATH`, `DEFAULT_EVAL_BENCHMARK_REPORT_PATH`, `DEFAULT_EVAL_BENCHMARK_SUMMARY_PATH`, `DEFAULT_EVAL_MAX_REGRESSION_DELTA` (`0.05`), `DEFAULT_EVAL_MIN_VALID_RATIO` (`0.75`), and per-mode `DEFAULT_EVAL_THRESHOLDS` to `src/config.py` while preserving `DEFAULT_TEMPERATURE = 0.0`.
- Implemented `src/eval_benchmark.py` with Pydantic v2 `BenchmarkCheckRecord` and `BenchmarkReport` schemas, `load_eval_report()`, `load_thresholds_override()`, `evaluate_benchmark()`, `render_benchmark_markdown()` (7-column table + `PASS`/`FAIL` banner + `## Failed Checks`), `save_benchmark_report()` (atomic UTF-8 + `allow_nan=False`), and CLI flags (`--report`, `--baseline`, `--thresholds`, `--modes`, `--max-regression`, `--min-valid-ratio`, `--output`, `--live` with `is_api_key_configured()` gating and `_redact_secrets()` error sanitization).
- Built `tests/test_eval_benchmark.py` with 9 offline unit and CLI integration tests covering config constants, PQC baseline pass (12/12), floor/null-metric failure, threshold overrides, mode subset filtering, relative-drop regression, `min_valid_ratio` gating, CLI bounds / `--baseline none`, and mocked `--live` delegation + secret redaction.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end regression benchmark tracer** - `c0ece49` (feat)
2. **Task 2: Expand benchmark CLI and comprehensive offline unit tests** - `95ecb4c` (feat)

## Files Created/Modified
- `src/config.py` - Added Phase 4 regression benchmarking constants and per-mode `DEFAULT_EVAL_THRESHOLDS`.
- `src/eval_benchmark.py` - Created regression benchmark harness, Pydantic models, Markdown renderer, atomic writer, and CLI.
- `tests/test_eval_benchmark.py` - Created standalone offline unit and CLI integration test suite.

## Decisions Made
- Calibrated per-mode `DEFAULT_EVAL_THRESHOLDS` (`dense_only`, `hybrid_rrf`, `hybrid_reranked`, `default`) against the Phase 3 PQC baseline so each retrieval configuration is gated against its expected performance envelope.
- Enforced `valid_ratio >= 0.75` (`DEFAULT_EVAL_MIN_VALID_RATIO`) rather than rejecting `failed_count > 0` so transient single-sample Free Tier skips (`11/12 = 0.9167`) in `hybrid_reranked` pass while total metric failures (`0/12`) fail.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `src/eval_benchmark.py` and `tests/test_eval_benchmark.py` are ready for Plan 04-02 (`.github/workflows/eval_ci.yml`, tracked PQC benchmark artifacts, and `README.md` / `SRS.md` / `CHANGELOG.md` documentation sync).

## Self-Check: PASSED

---
*Phase: 04-regression-benchmarking*
*Completed: 2026-12-08*
