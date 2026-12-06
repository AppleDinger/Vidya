---
phase: "2"
slug: "synthetic-qa-dataset-generation"
status: validated
nyquist_compliant: true
wave_0_complete: true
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
| **Estimated runtime** | ~5 seconds (offline suite); ~80 seconds (slow live 12-sample phase-gate smoke check) |

---

## Sampling Rate

- **After every task commit (fast offline `<15s`):** Run `.\venv\Scripts\python.exe tests\test_sanity.py; .\venv\Scripts\python.exe tests\test_eval_dataset.py`
- **After every plan wave (fast offline `<15s`):** Run `.\venv\Scripts\python.exe tests\test_sanity.py; .\venv\Scripts\python.exe tests\test_eval_dataset.py; .\venv\Scripts\python.exe -m src.eval_dataset --help`
- **Phase gate before `/gsd-verify-work` (slow live smoke `~80s`):** Full offline suite green + slow live phase-gate smoke run (`.\venv\Scripts\python.exe -m src.eval_dataset --pdf assets/Partially_Hybrid_PQC_Auth.pdf --num-samples 12 --seed 42`, ~80s due to 12 Gemini calls paced at `DEFAULT_EVAL_REQUEST_DELAY_SECONDS=6.5`)
- **Max offline feedback latency:** 15 seconds (per-commit and per-wave checks stay well under the 30s Nyquist threshold; the ~80s live API smoke run is explicitly scoped as a phase-gate command)

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 2-01-01 | 01 | 1 | EVAL-01 | T-02-01 | `is_api_key_configured()` gates Gemini calls; clean error on missing key | unit | `.\venv\Scripts\python.exe tests\test_eval_dataset.py` | ✅ | ✅ green |
| 2-01-02 | 01 | 1 | EVAL-02 | T-02-02 | `reference_contexts`, `pages`, `chunk_indices` copied from source `Document.metadata`; no `api_key` in artifacts | unit | `.\venv\Scripts\python.exe tests\test_eval_dataset.py` | ✅ | ✅ green |
| 2-01-03 | 01 | 1 | EVAL-01, EVAL-02 | T-02-03 | Path resolution via `pathlib.Path` + `load_pdf()` existence check; slow live phase-gate smoke (~80s) | smoke (phase-gate, ~80s) | `.\venv\Scripts\python.exe -m src.eval_dataset --pdf assets/Partially_Hybrid_PQC_Auth.pdf --num-samples 12 --seed 42` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/test_eval_dataset.py` — offline unit tests covering `EVAL-01` and `EVAL-02` (mocked LLM structured output, `429` retry/model fallback, missing API key guard, deterministic sampling with `seed`, JSONL + metadata persistence, 1-indexed page/chunk lineage preservation, RAGAS `SingleTurnSample` projection, bibliography-gap proximity guard).
- [x] `.\venv\Scripts\python.exe -m src.eval_dataset --help` — CLI entrypoint verification without API key configured.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Live Gemini QA generation quality & rate-limit resilience on `assets/Partially_Hybrid_PQC_Auth.pdf` | EVAL-01, EVAL-02 | Requires live `GEMINI_API_KEY` quota and semantic spot-check of generated questions/answers against PDF pages | Completed & passed in `02-UAT.md` (`2/2` passed; `Partially_Hybrid_PQC_Auth_qa.jsonl` regenerated and verified) |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Offline feedback latency < 15s (slow live 12-sample smoke check explicitly scoped at ~80s phase-gate)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** validated 2026-12-07

## Validation Audit 2026-12-06

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
