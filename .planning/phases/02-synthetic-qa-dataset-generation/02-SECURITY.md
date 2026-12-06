---
phase: "02"
slug: "synthetic-qa-dataset-generation"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-06"
---

# Phase 02 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| CLI Args (`--pdf`, `--output`) -> Filesystem | Untrusted or malformed filesystem paths enter `src/eval_dataset.py` | Local filesystem paths and PDF file handles |
| PDF Content (`PyPDFLoader`) -> Gemini LLM Prompt | Untrusted text inside arbitrary PDF documents enters LLM synthesis prompts | Raw extracted PDF text chunks |
| `src.config` / `.env` -> `.meta.json` & JSONL & CLI Logs | Sensitive `GEMINI_API_KEY` / `GOOGLE_API_KEY` credentials must stay isolated from persisted artifacts and stdout | API credentials and dataset metadata |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-02-01 | Information Disclosure | `src/eval_dataset.py` (`save_qa_dataset`, CLI errors) | high | mitigate | `is_api_key_configured()` / `_ensure_active_api_key()` gate all Gemini calls (`src/eval_dataset.py`); `save_qa_dataset()` strips `GEMINI_API_KEY`/`GOOGLE_API_KEY`; `.gitignore` excludes `.env`; verified by `test_missing_api_key_raises_without_llm` & `test_idempotency_atomic_write_utf8_and_secret_hygiene`. | closed |
| T-02-02 | Tampering | `src/eval_dataset.py` (`_build_qa_prompt`, `generate_eval_dataset`) | high | mitigate | `with_structured_output(GeneratedQAItem, method="json_schema")` at `temperature=0.0`; prompt marks PDF chunks as untrusted data; `reference_contexts`, `source`, `file_name`, `pages`, and `chunk_indices` copied verbatim from `Document` objects (`12/12` empirical match). | closed |
| T-02-03 | Tampering | `src/eval_dataset.py` (`main`, `load_and_prepare_chunks`) | medium | mitigate | Resolves paths via `pathlib.Path`, validates existence and `.pdf` suffix before `load_pdf()`, rejects `num_samples <= 0` / empty chunks, and commits JSONL/`.meta.json` atomically via target-dir `NamedTemporaryFile` + `os.fsync` + `os.replace`. | closed |
| T-02-04 | Denial of Service | `src/eval_dataset.py` (`_invoke_structured_with_resilience`) | low | mitigate | Caps retries at `DEFAULT_EVAL_MAX_RETRIES=3`, paces requests with `request_delay_seconds`, and rotates across `AVAILABLE_LLM_MODELS` on `PerDay`/`RequestsPerDay` errors; verified by `test_resilient_invocation_retry_and_perday_model_fallback`. | closed |
| T-02-SC | Tampering | Python dependencies (`requirements.txt`, `./venv`) | high | mitigate | Zero new PyPI packages added in Phase 2 (`requirements.txt` unchanged; `ragas`/`pytest` deferred to Phase 3). | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

No accepted risks.

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-06 | 5 | 5 | 0 | gsd-secure-phase (L1) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-06

## Security Audit 2026-12-06

| Metric | Count |
|---|---|
| Threats found | 5 |
| Closed | 5 |
| Open | 0 |
