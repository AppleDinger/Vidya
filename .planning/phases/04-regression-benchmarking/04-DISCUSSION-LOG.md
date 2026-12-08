# Phase 04: Regression Benchmarking - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-08
**Phase:** 04-Regression Benchmarking
**Areas discussed:** CI/CD Workflow Integration, Benchmark Outputs & Documentation

---

## CI/CD Workflow Integration

### Q1: How should the CI/CD benchmark workflow be integrated?

| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) GitHub Actions (.github/workflows/) | Runs offline tests automatically on push/PR and supports manual dispatch for live eval. | ✓ |
| Local CLI/test runner only | No .github/workflows/ YAML; triggered manually or by an external runner. | |
| You decide | Let the agent choose based on the repo setup. | |

**User's choice:** (Recommended) GitHub Actions (.github/workflows/) — Runs offline tests automatically on push/PR and supports manual dispatch for live eval.
**Notes:** None

### Q2: What checks should run automatically on every push and pull request without an API key?

| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Offline unit tests + tracked baseline threshold check | Runs all tests/test_*.py plus the benchmark CLI against Partially_Hybrid_PQC_Auth_eval_report.json. | ✓ |
| Offline unit tests only | Runs tests/test_*.py without invoking the benchmark CLI on the tracked baseline report. | |
| You decide | Let the agent choose the cleanest offline gate. | |

**User's choice:** (Recommended) Offline unit tests + tracked baseline threshold check — Runs all tests/test_*.py plus the benchmark CLI against Partially_Hybrid_PQC_Auth_eval_report.json.
**Notes:** None

### Q3: When should the live Gemini RAGAS evaluation job run in GitHub Actions?

| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Manual workflow_dispatch only | Preserves Free Tier Gemini quota; maintainers trigger live eval + threshold gate on demand when GEMINI_API_KEY is configured. | ✓ |
| Manual workflow_dispatch + weekly schedule | Runs on demand and on a weekly cron if GEMINI_API_KEY is configured. | |
| Automatic on push to main (when secret exists) | Runs live RAGAS eval on every merge to main. | |

**User's choice:** (Recommended) Manual workflow_dispatch only — Preserves Free Tier Gemini quota; maintainers trigger live eval + threshold gate on demand when GEMINI_API_KEY is configured.
**Notes:** None

### Q4: How should the GitHub Actions workflow handle dependencies, secrets, and CI artifacts?

| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Pip cache + secret-gated live job + artifact upload | Caches pip dependencies, guards live job on GEMINI_API_KEY, and uploads benchmark reports as CI artifacts. | ✓ |
| Minimal stdout-only workflow | Installs requirements.txt and logs pass/fail to stdout without uploading artifacts. | |
| You decide | Let the agent apply standard GitHub Actions best practices. | |

**User's choice:** (Recommended) Pip cache + secret-gated live job + artifact upload — Caches pip dependencies, guards live job on GEMINI_API_KEY, and uploads benchmark reports as CI artifacts.
**Notes:** None

---

## Benchmark Outputs & Documentation

### Q1: What output artifacts should a benchmark run produce in data/eval_results/?

| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Both JSON benchmark report and Markdown summary | Mirrors Phase 3 (eval_scoring.py) with atomic UTF-8 writes for machine + human consumption. | ✓ |
| Markdown summary + stdout only | Writes a Markdown summary file and relies on exit code for automation. | |
| Stdout pass/fail table only | Prints pass/fail summary to console without writing report files. | |

**User's choice:** (Recommended) Both JSON benchmark report and Markdown summary — Mirrors Phase 3 (eval_scoring.py) with atomic UTF-8 writes for machine + human consumption.
**Notes:** None

### Q2: Should the validated PQC benchmark report be tracked in git as a pre-v0.6 reference?

| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Yes — track validated PQC benchmark JSON + MD in git | Provides an auditable pre-v0.6 baseline in data/eval_results/ (matching Phase 3 D-11), with --output for ad-hoc runs. | ✓ |
| No — gitignore benchmark reports | Keep benchmark outputs local or as CI artifacts only. | |
| You decide | Let the agent choose based on Phase 3 conventions. | |

**User's choice:** (Recommended) Yes — track validated PQC benchmark JSON + MD in git — Provides an auditable pre-v0.6 baseline in data/eval_results/ (matching Phase 3 D-11), with --output for ad-hoc runs.
**Notes:** None

### Q3: Where should threshold rules and repeatable benchmark instructions be documented?

| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) README.md Evaluation & Benchmarking section + SRS.md + CHANGELOG.md | Gives developers/reviewers a clear CLI + threshold + CI runbook in README.md while syncing SRS.md and CHANGELOG.md. | ✓ |
| Dedicated docs/BENCHMARKING.md + SRS.md + CHANGELOG.md | Keeps README.md minimal and places the benchmark runbook in docs/BENCHMARKING.md. | |
| SRS.md + CHANGELOG.md only | Documents threshold rules only in SRS.md and CHANGELOG.md. | |

**User's choice:** (Recommended) README.md Evaluation & Benchmarking section + SRS.md + CHANGELOG.md — Gives developers/reviewers a clear CLI + threshold + CI runbook in README.md while syncing SRS.md and CHANGELOG.md.
**Notes:** None

### Q4: What level of detail should the Markdown benchmark summary include?

| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Verdict banner + per-mode table with Actual, Threshold, Baseline Delta, and PASS/FAIL | Clear at a glance in GitHub PRs/UI and matches Phase 3 summary style. | ✓ |
| Compact pass/fail table only | Lists Actual vs. Threshold and PASS/FAIL without baseline deltas. | |
| You decide | Let the agent match Phase 3's eval_summary.md style. | |

**User's choice:** (Recommended) Verdict banner + per-mode table with Actual, Threshold, Baseline Delta, and PASS/FAIL — Clear at a glance in GitHub PRs/UI and matches Phase 3 summary style.
**Notes:** None

---

## the agent's Discretion

- Threshold Policy (unselected gray area): default minimum RAGAS metric thresholds in `src/config.py`, per-mode vs. primary-mode (`hybrid_reranked`) gating, optional JSON/CLI overrides, and relative-drop vs. absolute floor rules.
- Harness Execution & Failure Handling (unselected gray area): module/CLI design (`src/eval_benchmark.py`), offline `EvalReport` JSON check vs. optional live `run_evaluation()` mode, and handling of `null`/failed sample counts.

## Deferred Ideas

None — discussion stayed within phase scope.
