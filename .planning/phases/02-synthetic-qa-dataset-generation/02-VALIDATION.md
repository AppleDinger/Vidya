---
phase: "2"
slug: "synthetic-qa-dataset-generation"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-06"
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Standalone Python test runner (`tests/test_sanity.py`) + Python stdlib `unittest` |
| **Config file** | None (`tests/test_sanity.py` executed directly via `.\venv\Scripts\python.exe tests\test_sanity.py`) |
| **Quick run command** | `.\venv\Scripts\python.exe tests\test_sanity.py` |
| **Full suite command** | `.\venv\Scripts\python.exe tests\test_sanity.py; .\venv\Scripts\python.exe tests\test_eval_dataset.py` |
| **Estimated runtime** | ~5 seconds (offline suite) |

---

## Sampling Rate

- **After every task commit:** Run `.\venv\Scripts\python.exe tests\test_sanity.py; .\venv\Scripts\python.exe tests\test_eval_dataset.py`
- **After every plan wave:** Run `.\venv\Scripts\python.exe tests\test_sanity.py; .\venv\Scripts\python.exe tests\test_eval_dataset.py; .\venv\Scripts\python.exe -m src.eval_dataset --help`
- **Before `/gsd-verify-work`:** Full offline suite green + live smoke run on `assets/Partially_Hybrid_PQC_Auth.pdf`
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 2-01-01 | 01 | 1 | EVAL-01 | T-02-01 | `is_api_key_configured()` gates Gemini calls; clean error on missing key | unit | `.\venv\Scripts\python.exe tests\test_eval_dataset.py` | ❌ W0 | ⬜ pending |
| 2-01-02 | 01 | 1 | EVAL-02 | T-02-02 | `reference_contexts`, `pages`, `chunk_indices` copied from source `Document.metadata`; no `api_key` in artifacts | unit | `.\venv\Scripts\python.exe tests\test_eval_dataset.py` | ❌ W0 | ⬜ pending |
| 2-01-03 | 01 | 1 | EVAL-01, EVAL-02 | T-02-03 | Path resolution via `pathlib.Path` + `load_pdf()` existence check; live smoke generation | smoke | `.\venv\Scripts\python.exe -m src.eval_dataset --pdf assets/Partially_Hybrid_PQC_Auth.pdf --num-samples 12` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_eval_dataset.py` — offline unit tests covering `EVAL-01` and `EVAL-02` (mocked LLM structured output, `429` retry/model fallback, missing API key guard, deterministic sampling with `seed`, JSONL + metadata persistence, 1-indexed page/chunk lineage preservation, RAGAS `SingleTurnSample` projection).
- [ ] `.\venv\Scripts\python.exe -m src.eval_dataset --help` — CLI entrypoint verification without API key configured.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Live Gemini QA generation quality & rate-limit resilience on `assets/Partially_Hybrid_PQC_Auth.pdf` | EVAL-01, EVAL-02 | Requires live `GEMINI_API_KEY` quota and semantic spot-check of generated questions/answers against PDF pages | Run `.\venv\Scripts\python.exe -m src.eval_dataset --pdf assets/Partially_Hybrid_PQC_Auth.pdf --num-samples 12` and inspect generated JSONL + `.meta.json` |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
