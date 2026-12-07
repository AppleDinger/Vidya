---
phase: "03"
slug: "automated-scoring-suite"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-08"
---

# Phase 03 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| PyPI Registry → `./venv` | External package download (`ragas>=0.4.0,<0.5.0`) | Signed/wheel package artifacts |
| Dataset JSONL / CLI args → `src/eval_scoring.py` | Local dataset paths, CLI flags, and `.meta.json` inputs parsed before execution | Unprivileged local paths & Pydantic records |
| `src/eval_scoring.py` → Gemini API / RAGAS Judge | External LLM & embedding calls carrying `GEMINI_API_KEY` | API key credential + QA prompts/contexts |
| `src/eval_scoring.py` → `data/eval_results/` & `data/eval_chroma_db/` | Persistence of git-tracked diagnostic reports and gitignored isolated vectorstore | Evaluation scores, chunk metadata, redacted errors |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-03-01 | Information Disclosure | `save_eval_report()` (`src/eval_scoring.py`) | high | mitigate | No credential fields in `EvalReport`; `_redact_secrets()` strips `AIza...` and `GEMINI_API_KEY`/`GOOGLE_API_KEY`; verified in `tests/test_eval_scoring.py` | closed |
| T-03-02 | Tampering | `save_eval_report()` & `.eval_index_meta.json` | medium | mitigate | `_atomic_write_text()` (`NamedTemporaryFile` + `os.fsync` + `os.replace`) and `json.dumps(..., allow_nan=False)` | closed |
| T-03-03 | Information Disclosure | `data/eval_chroma_db/` (`.gitignore`) | medium | mitigate | `data/eval_chroma_db/` listed at `.gitignore:21`; confirmed excluded from `git status --short` | closed |
| T-03-04 | Tampering / DoS | CLI & dataset pre-flight (`src/eval_scoring.py`) | low | mitigate | `_ensure_active_api_key()`, dataset/PDF existence checks, and `QASampleRecord` validation before any GenAI/RAGAS call | closed |
| T-03-05 | Information Disclosure | `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json` & `.md` | high | mitigate | `_redact_secrets()` applied to all persisted error strings; live baseline report verified free of `AIza`, `GEMINI_API_KEY`, and `NaN` | closed |
| T-03-06 | Tampering / Availability | Mid-run quota exhaustion / `NaN` scores (`score_retrieval_mode`) | medium | mitigate | `_sanitize_score()` converts `NaN`/`Inf` to `None`, aggregates over valid scores, and persists partial JSON/MD atomically with `allow_nan=False` | closed |
| T-03-SC | Tampering | PyPI `ragas` install (`requirements.txt`) | high | mitigate | Approved via `blocking-human` checkpoint in Plan 03-01 Task 1 before `pip install` and pinned as `ragas>=0.4.0,<0.5.0` at `requirements.txt:12` | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

No accepted risks.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-08 | 7 | 7 | 0 | gsd-secure-phase (L1 ASVS verification) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-08
