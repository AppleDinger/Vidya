---
phase: 02-synthetic-qa-dataset-generation
verified: 2026-12-06T00:46:57Z
status: human_needed
score: 13/13 must-haves verified
covered_files:
  - .planning/phases/02-synthetic-qa-dataset-generation/02-01-PLAN.md
  - .planning/phases/02-synthetic-qa-dataset-generation/02-01-SUMMARY.md
  - data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl
  - data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json
  - src/config.py
  - src/eval_dataset.py
  - tests/test_eval_dataset.py
covered_digest: "v4:sha256:15983694e9a185a87db0b222cdb9f2f837b2e11dae8d97c8658712dfd5c03714"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 8
  total: 8
  not_honored: []
prohibitions_flagged:
  - statement: "MUST NOT generate reference answers with temperature > 0.0 or invent claims ungrounded in the provided PDF chunks (per D-01)"
    status: unverified
    tier: judgment
    flag: "unverified-prohibition — human review recommended"
    evidence: "temperature=DEFAULT_TEMPERATURE (0.0) enforced at src/eval_dataset.py:400 and strict grounding prompt at lines 329-344; live semantic grounding of q001-q012 requires human spot-check."
  - statement: "MUST NOT allow the LLM to rewrite or paraphrase reference_contexts or fabricate 0-indexed/guessed page numbers instead of copying verbatim Document.page_content and 1-indexed Document.metadata (per D-02)"
    status: verified_by_code_and_artifact
    tier: judgment
    evidence: "GeneratedQAItem omits context/page fields; QASampleRecord copies verbatim Document.page_content and 1-indexed Document.metadata (src/eval_dataset.py:506-528); empirical check confirmed 12/12 records match PDF chunks verbatim."
  - statement: "MUST NOT misrepresent bibliography/reference-list noise or short boilerplate fragments as substantive technical QA pairs when substantive body chunks exist"
    status: unverified
    tier: judgment
    flag: "unverified-prohibition — human review recommended"
    evidence: "_is_low_signal_chunk filters <150-char and >=4 citation-tag chunks (109..125 filtered on Partially_Hybrid_PQC_Auth.pdf), but q007 (chunk_indices [108, 126, 127]) includes funding+REFERENCES[1..2] boundary chunk 108 stitched across 17 filtered bibliography chunks to Appendix A (flagged in 02-REVIEW.md WR-02)."
human_verification:
  - test: "Spot-check live semantic grounding and conceptual diversity in data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl (q001-q012)"
    expected: "All 12 generated questions and [Page X]-cited reference answers are factually faithful to their verbatim reference_contexts with zero ungrounded claims, and conceptual coverage is acceptable for Phase 3 RAGAS baseline scoring."
    why_human: "Unresolved edge probe (EVAL-01 unclassified) and unverified judgment-tier prohibition (D-01): offline mocked-LLM tests cannot mechanically prove semantic fidelity or conceptual value of live Gemini outputs (note q011 asks about VM artifact login credentials labeled technical_definition)."
  - test: "Review bibliography-boundary pairing on Partially_Hybrid_PQC_Auth-q007 (and 02-REVIEW.md open warnings WR-01..WR-06)"
    expected: "Confirm whether q007 (combining funding acknowledgements + REFERENCES [1..2] in chunk 108 on page 14 with Appendix A in chunks 126-127 on page 15 across 17 skipped bibliography chunks) is acceptable as-is for the Phase 3 baseline or should be remediated via WR-02 before proceeding."
    why_human: "Judgment-tier prohibition check: automated filter removed pure reference chunks 109-125, but chunk 108 had only 2 citation markers and was bridged across the filtered gap due to pool-index slicing (02-REVIEW.md WR-02)."
---

# Phase 2: Synthetic QA Dataset Generation Verification Report

**Phase Goal:** Automatically generate reproducible synthetic question-answer evaluation datasets with page lineage from representative technical PDFs.
**Verified:** 2026-12-06T00:46:57Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| SC-1 | Running the dataset generator against a technical PDF (`assets/Partially_Hybrid_PQC_Auth.pdf`) produces structured question, reference answer, and ground-truth context pairs | ✓ VERIFIED | `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` holds 12 `QASampleRecord` lines (4 `single_hop_factual`, 4 `technical_definition`, 4 `multi_context_reasoning`); `tests/test_eval_dataset.py` passes offline tracer + validation. |
| SC-2 | Generated QA artifacts persist cleanly to disk (JSON/JSONL) with source file and 1-indexed page lineage metadata | ✓ VERIFIED | `Partially_Hybrid_PQC_Auth_qa.jsonl` and `.meta.json` persist UTF-8 records with `source`, `file_name`, 1-indexed `page`/`pages` (`5..20`), and `chunk_index`/`chunk_indices`; verified `verbatim_ok=True` and `lineage_ok=True` against PDF chunks. |
| SC-3 | Generation handles Gemini rate limits gracefully and runs reproducibly with clear CLI/module entry points | ✓ VERIFIED | `_invoke_structured_with_resilience` paces requests, backs off on `429`/`500`/`503`, and rotates `AVAILABLE_LLM_MODELS` on `PerDay`; `sample_chunk_groups` is deterministic on `seed=42`; `./venv/Scripts/python.exe -m src.eval_dataset --help` exits 0. |
| T-1 | Synthetic QA generation runs strictly at `temperature=0.0` (`DEFAULT_TEMPERATURE`) grounded in source PDF chunks with zero ungrounded claims (D-01, EVAL-01) | ✓ VERIFIED | `src/eval_dataset.py:400` passes `temperature=DEFAULT_TEMPERATURE` (`0.0` in `src/config.py:62`) to `get_llm`; `_build_qa_prompt` enforces strict excerpt-only grounding (`src/eval_dataset.py:329-344`). Semantic grounding of live outputs routed to Human Verification #1. |
| T-2 | Every JSONL record retains auditable lineage (`sample_id`, `user_input`, `reference`, verbatim `reference_contexts`, `source`, `file_name`, 1-indexed `page`/`pages`, `chunk_index`/`chunk_indices`, `question_type`, `generation_model`, `seed`) | ✓ VERIFIED | `QASampleRecord` (`src/eval_dataset.py:75-90`) enforces all 13 fields; `generate_eval_dataset` populates contexts and 1-indexed metadata directly from `Document` objects (`lines 506-528`); empirical script confirmed 12/12 verbatim match. |
| T-3 | Dataset paths (`EVAL_DATASETS_DIR`) and Phase 2 defaults live solely in `src/config.py`, keeping `src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`, and `app.py` separated (D-03, D-04) | ✓ VERIFIED | `src/config.py:17,23,78-84` defines `EVAL_DATASETS_DIR` and `DEFAULT_EVAL_*`; `git diff --stat edfaea77..ae5aa0f` confirms only `src/config.py`, `src/eval_dataset.py`, `tests/test_eval_dataset.py`, and `data/eval_datasets/*` changed. |
| T-4 | All Gemini calls in `src/eval_dataset.py` gate on `src.config.is_api_key_configured()` and fail gracefully without API calls or secret leakage when key is missing (D-05, D-06) | ✓ VERIFIED | `generate_eval_dataset` calls `_ensure_active_api_key(api_key)` (`lines 93-107, 471-472`) before `load_pdf` or `get_llm`; `test_missing_api_key_raises_without_llm` verifies `get_llm` is never called; live dataset contains zero API key strings (`secret_clean=True`). |
| T-5 | Rate-limit resilience paces requests, detects `PerDay`/`RequestsPerDay` to rotate across `AVAILABLE_LLM_MODELS`, and backs off exponentially on `429`/`500`/`503` (EVAL-01) | ✓ VERIFIED | `src/eval_dataset.py:359-428, 492-493` implements pacing (`request_delay_seconds`), bounded backoff (`min(62.0, float(2 ** (attempt + 2)))`), and immediate `PerDay`/`RequestsPerDay` rotation; verified by `test_resilient_invocation_retry_and_perday_model_fallback`. |
| T-6 | Empty/missing input guard: missing PDF raises `FileNotFoundError`, 0 chunks or `num_samples <= 0` raise `ValueError` without partial files, and 1-chunk PDFs clamp sample count (EVAL-02 empty) | ✓ VERIFIED | `load_and_prepare_chunks` (`lines 176-188`) and `sample_chunk_groups` (`lines 217-236`) enforce all guards; verified by `test_low_signal_filtering_and_empty_single_chunk_guards`. |
| T-7 | Encoding and length equality: UTF-8 (`ensure_ascii=False`) I/O, `min_chunk_chars` measures Python `str` character length, manifest paths use `.as_posix()` (EVAL-02 encoding) | ✓ VERIFIED | `_atomic_write_text`, `save_qa_dataset`, and `load_qa_dataset` (`lines 548-662`) use `encoding="utf-8"`, `ensure_ascii=False`, and `_to_repo_posix_path` (`.as_posix()`); `len(text) < min_chunk_chars` (`line 134`); verified by `test_idempotency_atomic_write_utf8_and_secret_hygiene`. |
| T-8 | Idempotent deterministic runs: repeated runs with same PDF, seed, and output select identical `chunk_indices`/`pages` and overwrite without duplicate rows (EVAL-02 idempotency) | ✓ VERIFIED | `sample_chunk_groups` on `assets/Partially_Hybrid_PQC_Auth.pdf` with `seed=42` matched saved `chunk_indices` 12/12 (`matches_saved_chunk_indices=True`); `test_idempotency_atomic_write_utf8_and_secret_hygiene` verified byte-identical overwrite without duplicate lines. |
| T-9 | Interruption and concurrency safety: writes to target-dir temp file and commits via `os.replace` (EVAL-02 concurrency) | ✓ VERIFIED | `_atomic_write_text` (`lines 548-573`) uses `tempfile.NamedTemporaryFile(..., dir=target_path.parent, delete=False)`, `os.fsync`, `os.replace`, and unlinks `.tmp` on exception; verified via mocked `OSError` in `test_idempotency_atomic_write_utf8_and_secret_hygiene`. |
| T-10 | Code follows PEP 8, explicit type annotations, Google-style docstrings, atomic conventional commits, and `.gitignore` hygiene (D-06, D-07, D-08) | ✓ VERIFIED | All public functions in `src/eval_dataset.py` have explicit type hints and Google-style docstrings; 4 valid atomic commits (`e4fa208`, `cae8a47`, `7755566`, `ae5aa0f`); `.gitignore` preserves `.env`, `data/chroma_db/`, `data/uploads/`, `*.pdf`. |

**Score:** 13/13 truths verified (0 behavior-unverified; 2 human-judgment spot-checks routed to Human Verification below)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `src/config.py` | Centralized `EVAL_DATASETS_DIR` and `DEFAULT_EVAL_*` constants | ✓ VERIFIED | 96 lines; defines `EVAL_DATASETS_DIR` (`DATA_DIR / "eval_datasets"`), `DEFAULT_EVAL_NUM_SAMPLES=12`, `DEFAULT_EVAL_SEED=42`, `DEFAULT_EVAL_MIN_CHUNK_CHARS=150`, `DEFAULT_EVAL_REQUEST_DELAY_SECONDS=6.5`, `DEFAULT_EVAL_MAX_RETRIES=3`, `DEFAULT_EVAL_SCHEMA_VERSION="1.0"`. |
| `src/eval_dataset.py` | Deterministic QA generator, resilience wrapper, JSONL/`.meta.json` I/O, RAGAS projection, CLI | ✓ VERIFIED | 790 lines (`>= 180`); exports `GeneratedQAItem`, `QASampleRecord`, `sample_chunk_groups`, `generate_eval_dataset`, `save_qa_dataset`, `load_qa_dataset`, `to_ragas_records`, `main`. |
| `tests/test_eval_dataset.py` | Offline unit test suite for EVAL-01 and EVAL-02 | ✓ VERIFIED | 506 lines (`>= 120`); 8 standalone tests covering config, key gate, tracer round-trip, RAGAS projection, stratification, filtering/guards, `429`/`PerDay` fallback, idempotency, atomic replace, UTF-8, and secret hygiene. |
| `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` | 12-sample synthetic QA JSONL dataset | ✓ VERIFIED | 12 JSONL lines; 4 `single_hop_factual`, 4 `technical_definition`, 4 `multi_context_reasoning`; 1-indexed pages `5..20`; 100% verbatim match to source PDF chunks. |
| `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json` | Reproducibility manifest without secrets | ✓ VERIFIED | 17 lines; `schema_version="1.0"`, `seed=42`, `source_pdf="assets/Partially_Hybrid_PQC_Auth.pdf"`, `total_chunks_extracted=165`, `num_samples=12`, zero secrets. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| `src/eval_dataset.py` | `src/config.py` | `from src.config import (...)` | ✓ WIRED | Lines 30-44 import `AVAILABLE_LLM_MODELS`, `DEFAULT_*`, `EVAL_DATASETS_DIR`, `is_api_key_configured`; `gsd-tools verify.key-links` passed. |
| `src/eval_dataset.py` | `src/ingestion.py` | `from src.ingestion import chunk_documents, load_pdf` | ✓ WIRED | Line 45 imports both functions alphabetically per PEP 8 and calls them at lines 182-183 (`gsd-tools verify.key-links` regex expected `load_pdf.*chunk_documents` order, but actual code wiring is complete). |
| `src/eval_dataset.py` | `src/chain.py` | `from src.chain import get_llm` | ✓ WIRED | Line 29 imports `get_llm`, invoked at line 400 with `temperature=DEFAULT_TEMPERATURE`; `gsd-tools verify.key-links` passed. |
| `tests/test_eval_dataset.py` | `src/eval_dataset.py` | `from src.eval_dataset import (...)` | ✓ WIRED | Lines 22-31 import and exercise all public functions and resilience/filter helpers; `gsd-tools verify.key-links` passed. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `src/eval_dataset.py` | `chunks` | `src.ingestion.load_pdf` + `chunk_documents` | Yes (165 chunks from `assets/Partially_Hybrid_PQC_Auth.pdf`) | ✓ FLOWING |
| `src/eval_dataset.py` | `records` (`reference_contexts`, `pages`, `chunk_indices`) | `sample_chunk_groups` + `ChatGoogleGenerativeAI.with_structured_output(GeneratedQAItem)` | Yes (12 live grounded QA pairs matching PDF chunks verbatim) | ✓ FLOWING |
| `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` | Persisted JSONL rows | `save_qa_dataset` from `generate_eval_dataset` | Yes (12 validated records, reloadable via `load_qa_dataset` & `to_ragas_records`) | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Existing regression suite | `./venv/Scripts/python.exe tests/test_sanity.py` | Exit 0 (`All sanity checks passed successfully!`) | ✓ PASS |
| Phase 2 offline unit suite | `./venv/Scripts/python.exe tests/test_eval_dataset.py` | Exit 0 (8/8 tests passed) | ✓ PASS |
| CLI entrypoint without API call | `./venv/Scripts/python.exe -m src.eval_dataset --help` | Exit 0 (prints `--pdf`, `--output`, `--num-samples`, `--seed`, etc.) | ✓ PASS |
| Dataset verbatim & lineage check | `./venv/Scripts/python.exe -c "..."` (comparing JSONL vs `load_and_prepare_chunks` + `sample_chunk_groups`) | `total_chunks: 165 records: 12`, `verbatim_ok: True`, `lineage_ok: True`, `deterministic_real_pdf: True`, `matches_saved_chunk_indices: True`, `secret_clean: True` | ✓ PASS |

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|-----------|------------|--------|---------|----------|-----------------|---------|
| `tests/test_eval_dataset.py` | EVAL-01, EVAL-02 | 8 | 0 | 0 | Value & Behavioral | ✓ VALID |
| `tests/test_sanity.py` | Regression | 5 | 0 | 0 | Value & Behavioral | ✓ VALID |

**Disabled tests on requirements:** 0
**Circular patterns detected:** 0
**Insufficient assertions:** 0

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| EVAL-01 | `02-01-PLAN.md` | Automatically generate synthetic QA evaluation pairs from representative technical PDFs | ✓ SATISFIED (pending human semantic spot-check) | `src/eval_dataset.py` generates 12 grounded QA pairs from `assets/Partially_Hybrid_PQC_Auth.pdf` at `temperature=0.0` with `429`/`PerDay` resilience; offline suite green; live semantic quality routed to human spot-check. |
| EVAL-02 | `02-01-PLAN.md` | Persist synthetic QA datasets in reproducible structured format (JSON/JSONL) retaining source document, 1-indexed page lineage, and question-type metadata | ✓ SATISFIED | `save_qa_dataset` / `load_qa_dataset` / `to_ragas_records` persist atomic UTF-8 JSONL + `.meta.json` with `source`, `file_name`, 1-indexed `page`/`pages`, `chunk_index`/`chunk_indices`, `question_type`, `generation_model`, `seed`. |

**Orphaned requirements:** None (REQUIREMENTS.md maps only `EVAL-01` and `EVAL-02` to Phase 2).

### Decision Coverage

`node ./.agents/gsd-core/bin/gsd-tools.cjs query check.decision-coverage-verify` returned:
- **Honored:** 8 / 8 (`not_honored: []`)
- **Message:** All trackable CONTEXT.md decisions are honored by shipped artifacts.

### Prohibitions Review (PLAN `must_haves.prohibitions`)

1. **`MUST NOT generate reference answers with temperature > 0.0 or invent claims ungrounded in the provided PDF chunks (per D-01)`** — `unverified-prohibition — human review recommended` (judgment-tier). Code enforces `temperature=0.0` and strict grounding instructions; human spot-check of live Gemini outputs in `Partially_Hybrid_PQC_Auth_qa.jsonl` is requested below.
2. **`MUST NOT allow the LLM to rewrite or paraphrase reference_contexts or fabricate 0-indexed/guessed page numbers instead of copying verbatim Document.page_content and 1-indexed Document.metadata (per D-02)`** — Verified in code (`GeneratedQAItem` excludes context/page fields; copied verbatim from `Document`) and empirically (`verbatim_ok=True`, `lineage_ok=True` across all 12 records).
3. **`MUST NOT misrepresent bibliography/reference-list noise or short boilerplate fragments as substantive technical QA pairs when substantive body chunks exist`** — `unverified-prohibition — human review recommended` (judgment-tier). Pure bibliography chunks `109..125` were filtered out, but `Partially_Hybrid_PQC_Auth-q007` (`chunk_indices: [108, 126, 127]`) includes boundary chunk `108` (funding acknowledgements + `REFERENCES [1]..[2]`) stitched across 17 skipped reference chunks to Appendix A (`02-REVIEW.md` `WR-02`).

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `src/eval_dataset.py` | 273-276 | `multi_context_reasoning` slices filtered `pool` without checking `chunk_index` gap (`02-REVIEW.md` `WR-02`) | ⚠️ Warning | Caused `Partially_Hybrid_PQC_Auth-q007` to pair page 14 chunk `108` with page 15 chunks `126-127` across 17 filtered bibliography chunks. |
| `src/eval_dataset.py` | 281-288 | Deduplication keys on `chunk_index` metadata rather than pool position (`02-REVIEW.md` `WR-01`) | ℹ️ Info / Warning | Affects callers passing raw un-chunked docs lacking `chunk_index` (canonical `load_and_prepare_chunks` always sets sequential `chunk_index`). |
| `src/eval_dataset.py` | 408-426, 489-504, 134-137 | `except ValueError` catches `ValidationError`; `PerDay` exhausted model can be re-queued; `min_chunk_chars <= 0` zero-division guard (`02-REVIEW.md` `WR-03`, `WR-04`, `WR-05`) | ℹ️ Info / Warning | Non-blocking edge cases documented in `02-REVIEW.md` (`0` blockers, `0` debt markers `TBD`/`FIXME`/`XXX`). |

**Anti-patterns:** 0 blockers (`TBD`/`FIXME`/`XXX` = 0, stubs = 0), warnings surfaced from `02-REVIEW.md` for human awareness.

### Human Verification Required

### 1. Live Semantic Grounding & Conceptual Diversity Spot-Check (`EVAL-01`)

**Test:** Inspect `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` (`q001`–`q012`) alongside `assets/Partially_Hybrid_PQC_Auth.pdf`, paying particular attention to `[Page X]` citations, factual faithfulness to `reference_contexts`, and `q011` (VM artifact login credentials labeled `technical_definition`).
**Expected:** All 12 generated questions and reference answers are factually grounded in their verbatim excerpts without hallucinated claims and form an acceptable baseline evaluation dataset for Phase 3 RAGAS scoring.
**Why human:** `02-01-PLAN.md` explicitly surfaced `EVAL-01 unclassified` as an unresolved edge probe and `must_haves.prohibitions` #1 is judgment-tier; offline unit tests with mocked LLMs cannot verify live semantic quality.

### 2. Bibliography-Boundary Multi-Context Pairing Review (`WR-02` / Prohibition #3)

**Test:** Inspect `Partially_Hybrid_PQC_Auth-q007` (`pages: [14, 15]`, `chunk_indices: [108, 126, 127]`) in `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` and review open findings `WR-01`–`WR-06` in `.planning/phases/02-synthetic-qa-dataset-generation/02-REVIEW.md`.
**Expected:** Confirm whether `q007` (asking about research funding on page 14 + Appendix A definitions on page 15 across filtered bibliography chunks `109..125`) is acceptable in the baseline dataset or whether `WR-02` (enforcing adjacent `chunk_index` proximity for `multi_context_reasoning`) should be fixed and the dataset regenerated before Phase 3.
**Why human:** Requires human judgment on dataset acceptability and code-review warning triage (`02-REVIEW-DISPOSITION.md`).

### Gaps Summary

No blocking structural, wiring, or automated test gaps were found (`13/13` must-haves verified programmatically, `tests/test_sanity.py` and `tests/test_eval_dataset.py` pass exit 0, `8/8` CONTEXT.md decisions honored, `0` secret leaks). Phase status is set to `human_needed` to complete the planned live semantic quality spot-check (`EVAL-01` unresolved edge probe) and judgment-tier prohibition/code-review triage (`q007` / `02-REVIEW.md` `WR-01`–`WR-06`) before transitioning to Phase 3.

---

_Verified: 2026-12-06T00:46:57Z_
_Verifier: the agent (gsd-verifier)_
