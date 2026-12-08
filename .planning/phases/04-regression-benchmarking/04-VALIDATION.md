---
phase: "04"
slug: "regression-benchmarking"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-08"
---

# Phase 04 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Standalone Python `assert` scripts (`__main__` runner, matching `tests/test_sanity.py`) |
| **Config file** | None (`pytest` is not in `requirements.txt` or `venv`) |
| **Quick run command** | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` |
| **Full suite command** | `.\venv\Scripts\python.exe tests/test_sanity.py; .\venv\Scripts\python.exe tests/test_eval_dataset.py; .\venv\Scripts\python.exe tests/test_eval_scoring.py; .\venv\Scripts\python.exe tests/test_eval_benchmark.py` |
| **Estimated runtime** | ~5 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.\venv\Scripts\python.exe tests/test_eval_benchmark.py`
- **After every plan wave:** Run `.\venv\Scripts\python.exe tests/test_sanity.py; .\venv\Scripts\python.exe tests/test_eval_dataset.py; .\venv\Scripts\python.exe tests/test_eval_scoring.py; .\venv\Scripts\python.exe tests/test_eval_benchmark.py`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 04-01-01 | 01 | 1 | EVAL-05 | T-04-01 | Pydantic `EvalReport.model_validate_json()` + CLI validation (`min_valid_ratio`, `max_regression >= 0`) + atomic UTF-8 JSON/MD writes with secret redaction | unit | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` | ❌ W0 | ⬜ pending |
| 04-01-02 | 01 | 1 | EVAL-05 | T-04-02 | `--live` mode gates on `is_api_key_configured()` and delegates to `run_evaluation()` cleanly without leaking secrets | unit (mocked) | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` | ❌ W0 | ⬜ pending |
| 04-02-01 | 02 | 2 | EVAL-06 | T-04-03 | `.github/workflows/eval_ci.yml` runs offline on `push`/`pull_request` with zero secret access; `workflow_dispatch` live job guards `secrets.GEMINI_API_KEY` | structural | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` | ❌ W0 | ⬜ pending |
| 04-02-02 | 02 | 2 | EVAL-05, EVAL-06 | — | Tracked PQC benchmark JSON/Markdown reports generated without secrets or NaN + `README.md`, `SRS.md`, `CHANGELOG.md` synced | integration | `.\venv\Scripts\python.exe src/eval_benchmark.py --report data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_eval_benchmark.py` — offline unit, CLI, and CI YAML validation tests for `EVAL-05` and `EVAL-06`
- [ ] `src/eval_benchmark.py` — regression benchmark harness & CLI
- [ ] `.github/workflows/eval_ci.yml` — GitHub Actions CI workflow

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| GitHub Actions `eval_ci.yml` execution on GitHub runner | EVAL-06 | Requires pushing to GitHub remote with Actions enabled | Push branch / open PR to verify offline CI job passes; trigger `workflow_dispatch` with `GEMINI_API_KEY` secret configured if live CI run is desired. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
