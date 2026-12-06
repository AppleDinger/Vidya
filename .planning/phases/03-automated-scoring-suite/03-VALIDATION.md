---
phase: "03"
slug: "automated-scoring-suite"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-07"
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
| **Estimated runtime** | ~5 seconds (offline suite) |

---

## Sampling Rate

- **After every task commit:** Run `./venv/Scripts/python.exe tests/test_eval_scoring.py`
- **After every plan wave:** Run `./venv/Scripts/python.exe tests/test_sanity.py; ./venv/Scripts/python.exe tests/test_eval_dataset.py; ./venv/Scripts/python.exe tests/test_eval_scoring.py`
- **Before `/gsd-verify-work`:** Full offline suite green + live PQC scoring validation run producing tracked baseline in `data/eval_results/`
- **Max feedback latency:** 10 seconds (offline tests)

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | EVAL-03 | T-03-01 / T-03-03 | Pre-flight API key gating, `data/eval_chroma_db/` gitignored, `ragas` installed | unit | `./venv/Scripts/python.exe tests/test_eval_scoring.py` | ❌ W0 | ⬜ pending |
| 03-01-02 | 01 | 1 | EVAL-03, EVAL-04 | T-03-02 | Mocked `evaluate()` + `build_rag_chain()`, `NaN`/error tolerance, atomic JSON/MD write (`allow_nan=False`), no secrets in report | unit | `./venv/Scripts/python.exe tests/test_eval_scoring.py` | ❌ W0 | ⬜ pending |
| 03-01-03 | 01 | 1 | EVAL-03, EVAL-04 | T-03-02 | Live PQC scoring pass producing tracked baseline report in `data/eval_results/` | integration | `./venv/Scripts/python.exe -m src.eval_scoring` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `pip install "ragas>=0.4.0,<0.5.0"` in `./venv` (gated by package legitimacy human-verify checkpoint)
- [ ] `tests/test_eval_scoring.py` — offline test suite covering `EVAL-03` and `EVAL-04` with mocked `evaluate()`, `build_rag_chain()`, and `VectorStore` stubs

---

## Manual-Only Verifications

All phase behaviors have automated verification (offline mocked unit suite + live PQC CLI integration run).

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
