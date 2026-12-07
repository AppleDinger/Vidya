---
phase: "03"
slug: "automated-scoring-suite"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-07"
updated: "2026-12-08"
---

# Phase 03 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Standalone Python script (`assert` + `__main__` runner, matching `tests/test_sanity.py` and `tests/test_eval_dataset.py`) |
| **Config file** | None (not used in repository) |
| **Quick run command** | `./venv/Scripts/python.exe tests/test_eval_scoring.py` |
| **Full suite command** | `./venv/Scripts/python.exe tests/test_sanity.py; ./venv/Scripts/python.exe tests/test_eval_dataset.py; ./venv/Scripts/python.exe tests/test_eval_scoring.py` |
| **Estimated runtime** | ~32 seconds (full 3-suite offline run) |

---

## Sampling Rate

- **After every task commit:** Run `./venv/Scripts/python.exe tests/test_eval_scoring.py`
- **After every plan wave:** Run `./venv/Scripts/python.exe tests/test_sanity.py; ./venv/Scripts/python.exe tests/test_eval_dataset.py; ./venv/Scripts/python.exe tests/test_eval_scoring.py`
- **Before `/gsd-verify-work`:** Full offline suite green + live PQC scoring validation run producing tracked baseline in `data/eval_results/`
- **Max feedback latency:** 10 seconds (offline scoring tests)

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | EVAL-03 | T-03-SC / T-03-01 / T-03-03 | Human-verified `ragas>=0.4.0,<0.5.0` install, `data/eval_chroma_db/` gitignored, pre-flight API key gating | unit | `./venv/Scripts/python.exe tests/test_eval_scoring.py` | ✅ | ✅ green |
| 03-01-02 | 01 | 1 | EVAL-03, EVAL-04 | T-03-02 / T-03-04 | Mocked `evaluate()` + `build_rag_chain()`, atomic JSON/MD write (`allow_nan=False`), zero secrets in report | unit | `./venv/Scripts/python.exe tests/test_eval_scoring.py` | ✅ | ✅ green |
| 03-02-01 | 02 | 2 | EVAL-03, EVAL-04 | T-03-05 / T-03-06 | 3-mode comparison, multi-level aggregations, `429`/`PerDay` resilience, `NaN`/error tolerance, cache/rebuild, full CLI | unit | `./venv/Scripts/python.exe tests/test_eval_scoring.py` | ✅ | ✅ green |
| 03-02-02 | 02 | 2 | EVAL-03, EVAL-04 | T-03-05 | Live 12-sample 3-mode PQC scoring pass producing tracked secret-free baseline reports in `data/eval_results/` | integration | `./venv/Scripts/python.exe -m src.eval_scoring` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `pip install "ragas>=0.4.0,<0.5.0"` in `./venv` (approved via `blocking-human` checkpoint and pinned in `requirements.txt`)
- [x] `tests/test_eval_scoring.py` — offline test suite covering `EVAL-03` and `EVAL-04` (9/9 tests passing)

---

## Manual-Only Verifications

All phase behaviors have automated verification (offline mocked unit suite + live PQC CLI integration run).

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 10s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** validated 2026-12-08

## Validation Audit 2026-12-07

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
