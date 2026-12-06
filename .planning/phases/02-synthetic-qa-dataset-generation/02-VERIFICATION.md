---
phase: 02-synthetic-qa-dataset-generation
verified: 2026-12-06T17:59:58Z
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
covered_digest: "v4:sha256:183ced0d7725efe80e3bb75a1d5a56d2056183c32d35cd7d6d187d64175486cc"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 13/13
  gaps_closed:
    - "WR-01/WR-02 (02-UAT.md Test 2 gap): sample_chunk_groups now deduplicates by pool position and enforces chunk_index proximity (max_chunk_gap=2) via _is_proximate_window and _select_multi_context_positions; regression test [9/9] passes; Partially_Hybrid_PQC_Auth-q007 regenerated to contiguous chunk_indices [106, 107, 108] across pages [13, 14] with zero bibliography-gap bridging."
  gaps_remaining: []
  regressions: []
prohibitions_flagged:
  - statement: "MUST NOT generate reference answers with temperature > 0.0 or invent claims ungrounded in the provided PDF chunks (per D-01)"
    status: unverified
    tier: judgment
    flag: "unverified-prohibition — human review recommended"
    evidence: "temperature=DEFAULT_TEMPERATURE (0.0) enforced at src/eval_dataset.py:474 and strict grounding prompt at lines 403-417; UAT Test 1 passed on initial dataset, and all 12 regenerated records (q001-q012, generated_at 2026-12-06T17:56:45Z) cite [Page X] matching verbatim contexts, pending final user sign-off on regenerated dataset in 02-UAT.md Test 2."
  - statement: "MUST NOT allow the LLM to rewrite or paraphrase reference_contexts or fabricate 0-indexed/guessed page numbers instead of copying verbatim Document.page_content and 1-indexed Document.metadata (per D-02)"
    status: verified_by_code_and_artifact
    tier: judgment
    evidence: "GeneratedQAItem omits context/page fields; QASampleRecord copies verbatim Document.page_content and 1-indexed Document.metadata (src/eval_dataset.py:580-603); empirical check confirmed 12/12 regenerated records match PDF chunks verbatim (verbatim_ok=true, lineage_ok=true)."
  - statement: "MUST NOT misrepresent bibliography/reference-list noise or short boilerplate fragments as substantive technical QA pairs when substantive body chunks exist"
    status: unverified
    tier: judgment
    flag: "unverified-prohibition — human review recommended"
    evidence: "_is_low_signal_chunk filters chunks 109..125 and WR-02 proximity guard prevents bridging across bibliography gaps (max_multi_gap=1 across all 12 samples; q007 is now contiguous chunk_indices [106, 107, 108] on pages [13, 14]). However, chunk 108 contains funding acknowledgments plus REFERENCES [1..2] at the boundary, and 02-UAT.md Test 2 awaits user confirmation on the regenerated q007 and dataset."
human_verification:
  - test: "Confirm remediated Partially_Hybrid_PQC_Auth-q007 (chunk_indices [106, 107, 108], pages [13, 14]) and regenerated dataset (data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl, q001-q012) in 02-UAT.md Test 2, alongside open review items WR-03..WR-06 and IN-01..IN-03 in 02-REVIEW-DISPOSITION.md"
    expected: "Confirm regenerated q007 (zero bibliography-gap bridging, asking about future work directions and funding/acknowledgments across pages 13-14) and regenerated 12-sample dataset (generated_at 2026-12-06T17:56:45Z; note q011 now covers Major Claim C1 signature timings) are acceptable for Phase 3 RAGAS baseline scoring."
    why_human: "02-UAT.md Test 2 is explicitly pending user response on the regenerated dataset and q007, and judgment-tier prohibitions (#1, #3) require human confirmation of live Gemini semantic acceptability and warning disposition."
---

# Phase 2: Synthetic QA Dataset Generation Verification Report

**Phase Goal:** Automatically generate reproducible synthetic question-answer evaluation datasets with page lineage from representative technical PDFs.
**Verified:** 2026-12-06T17:59:58Z
**Status:** human_needed
**Re-verification:** Yes — after WR-01/WR-02 fix (`49f8e37`) and dataset regeneration (`02-UAT.md` Test 2 remediation)

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| SC-1 | Running the dataset generator against a technical PDF (`assets/Partially_Hybrid_PQC_Auth.pdf`) produces structured question, reference answer, and ground-truth context pairs | ✓ VERIFIED | Regenerated `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` holds 12 `QASampleRecord` lines (4 `single_hop_factual`, 4 `technical_definition`, 4 `multi_context_reasoning`); `tests/test_eval_dataset.py` passes 9/9 offline tests. |
| SC-2 | Generated QA artifacts persist cleanly to disk (JSON/JSONL) with source file and 1-indexed page lineage metadata | ✓ VERIFIED | `Partially_Hybrid_PQC_Auth_qa.jsonl` and `.meta.json` (`generated_at: 2026-12-06T17:56:45.666913+00:00`) persist UTF-8 records with `source`, `file_name`, 1-indexed `page`/`pages` (`5..20`), and `chunk_index`/`chunk_indices`; empirical check confirmed `verbatim_ok=true`, `lineage_ok=true`, `max_multi_gap=1`. |
| SC-3 | Generation handles Gemini rate limits gracefully and runs reproducibly with clear CLI/module entry points | ✓ VERIFIED | `_invoke_structured_with_resilience` paces requests, backs off on `429`/`500`/`503`, and rotates `AVAILABLE_LLM_MODELS` on `PerDay`; `sample_chunk_groups` is deterministic on `seed=42` (`matches_saved_chunk_indices=true`); `./venv/Scripts/python.exe -m src.eval_dataset --help` exits 0. |
| T-1 | Synthetic QA generation runs strictly at `temperature=0.0` (`DEFAULT_TEMPERATURE`) grounded in source PDF chunks with zero ungrounded claims (D-01, EVAL-01) | ✓ VERIFIED | `src/eval_dataset.py:474` passes `temperature=DEFAULT_TEMPERATURE` (`0.0` in `src/config.py:62`) to `get_llm`; `_build_qa_prompt` enforces strict excerpt-only grounding (`src/eval_dataset.py:403-417`). Final UAT confirmation of regenerated dataset routed to Human Verification #1. |
| T-2 | Every JSONL record retains auditable lineage (`sample_id`, `user_input`, `reference`, verbatim `reference_contexts`, `source`, `file_name`, 1-indexed `page`/`pages`, `chunk_index`/`chunk_indices`, `question_type`, `generation_model`, `seed`) | ✓ VERIFIED | `QASampleRecord` (`src/eval_dataset.py:75-90`) enforces all 13 fields; `generate_eval_dataset` populates contexts and 1-indexed metadata directly from `Document` objects (`lines 580-603`); empirical script confirmed 12/12 verbatim match (`verbatim_ok=true`, `lineage_ok=true`). |
| T-3 | Dataset paths (`EVAL_DATASETS_DIR`) and Phase 2 defaults live solely in `src/config.py`, keeping `src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`, and `app.py` separated (D-03, D-04) | ✓ VERIFIED | `src/config.py:17,23,78-84` defines `EVAL_DATASETS_DIR` and `DEFAULT_EVAL_*`; commit `49f8e37` modified only `src/eval_dataset.py`, `tests/test_eval_dataset.py`, `data/eval_datasets/*`, and `.planning/phases/02-*`. |
| T-4 | All Gemini calls in `src/eval_dataset.py` gate on `src.config.is_api_key_configured()` and fail gracefully without API calls or secret leakage when key is missing (D-05, D-06) | ✓ VERIFIED | `generate_eval_dataset` calls `_ensure_active_api_key(api_key)` (`lines 93-107, 545-546`) before `load_pdf` or `get_llm`; `test_missing_api_key_raises_without_llm` verifies `get_llm` is never called; regenerated dataset contains zero API key strings (`secret_clean=true`). |
| T-5 | Rate-limit resilience paces requests, detects `PerDay`/`RequestsPerDay` to rotate across `AVAILABLE_LLM_MODELS`, and backs off exponentially on `429`/`500`/`503` (EVAL-01) | ✓ VERIFIED | `src/eval_dataset.py:433-501, 566-567` implements pacing (`request_delay_seconds`), bounded backoff (`min(62.0, float(2 ** (attempt + 2)))`), and immediate `PerDay`/`RequestsPerDay` rotation; verified by `test_resilient_invocation_retry_and_perday_model_fallback`. |
| T-6 | Empty/missing input guard: missing PDF raises `FileNotFoundError`, 0 chunks or `num_samples <= 0` raise `ValueError` without partial files, and 1-chunk PDFs clamp sample count (EVAL-02 empty) | ✓ VERIFIED | `load_and_prepare_chunks` (`lines 153-188`) and `sample_chunk_groups` (`lines 262-307`) enforce all guards; verified by `test_low_signal_filtering_and_empty_single_chunk_guards`. |
| T-7 | Encoding and length equality: UTF-8 (`ensure_ascii=False`) I/O, `min_chunk_chars` measures Python `str` character length, manifest paths use `.as_posix()` (EVAL-02 encoding) | ✓ VERIFIED | `_atomic_write_text`, `save_qa_dataset`, and `load_qa_dataset` (`lines 622-736`) use `encoding="utf-8"`, `ensure_ascii=False`, and `_to_repo_posix_path` (`.as_posix()`); `len(text) < min_chunk_chars` (`line 134`); verified by `test_idempotency_atomic_write_utf8_and_secret_hygiene`. |
| T-8 | Idempotent deterministic runs: repeated runs with same PDF, seed, and output select identical `chunk_indices`/`pages` and overwrite without duplicate rows (EVAL-02 idempotency) | ✓ VERIFIED | `sample_chunk_groups` on `assets/Partially_Hybrid_PQC_Auth.pdf` with `seed=42` matched regenerated `chunk_indices` 12/12 (`matches_saved_chunk_indices=true`) and `q007` now selects contiguous `[106, 107, 108]`; `test_idempotency_atomic_write_utf8_and_secret_hygiene` and `test_multicontext_proximity_never_bridges_bibliography_gaps` both pass. |
| T-9 | Interruption and concurrency safety: writes to target-dir temp file and commits via `os.replace` (EVAL-02 concurrency) | ✓ VERIFIED | `_atomic_write_text` (`lines 622-646`) uses `tempfile.NamedTemporaryFile(..., dir=target_path.parent, delete=False)`, `os.fsync`, `os.replace`, and unlinks `.tmp` on exception; verified via mocked `OSError` in `test_idempotency_atomic_write_utf8_and_secret_hygiene`. |
| T-10 | Code follows PEP 8, explicit type annotations, Google-style docstrings, atomic conventional commits, and `.gitignore` hygiene (D-06, D-07, D-08) | ✓ VERIFIED | All public functions and new helpers (`_is_proximate_window`, `_select_multi_context_positions`) in `src/eval_dataset.py` have explicit type hints and docstrings; fix committed atomically (`49f8e37`); `.gitignore` preserves `.env`, `data/chroma_db/`, `data/uploads/`, `*.pdf`. |

**Score:** 13/13 truths verified (0 behavior-unverified; 1 pending human confirmation item from `02-UAT.md` Test 2)

### Advisory (New Scope, Unevidenced)

None.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `src/config.py` | Centralized `EVAL_DATASETS_DIR` and `DEFAULT_EVAL_*` constants | ✓ VERIFIED | 96 lines; defines `EVAL_DATASETS_DIR` (`DATA_DIR / "eval_datasets"`), `DEFAULT_EVAL_NUM_SAMPLES=12`, `DEFAULT_EVAL_SEED=42`, `DEFAULT_EVAL_MIN_CHUNK_CHARS=150`, `DEFAULT_EVAL_REQUEST_DELAY_SECONDS=6.5`, `DEFAULT_EVAL_MAX_RETRIES=3`, `DEFAULT_EVAL_SCHEMA_VERSION="1.0"`. |
| `src/eval_dataset.py` | Deterministic QA generator, proximity-guarded multi-context sampler, resilience wrapper, JSONL/`.meta.json` I/O, RAGAS projection, CLI | ✓ VERIFIED | 864 lines (`>= 180`); adds `_is_proximate_window` (lines 191-220) and `_select_multi_context_positions` (lines 223-259) plus pool-position `seen_positions` dedup (`line 336`). |
| `tests/test_eval_dataset.py` | Offline unit test suite for EVAL-01 and EVAL-02 | ✓ VERIFIED | 583 lines (`>= 120`); 9 standalone tests including `[9/9]` `test_multicontext_proximity_never_bridges_bibliography_gaps` (lines 490-563) covering WR-01/WR-02. |
| `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` | Regenerated 12-sample synthetic QA JSONL dataset | ✓ VERIFIED | 12 JSONL lines; 4 `single_hop_factual`, 4 `technical_definition`, 4 `multi_context_reasoning`; 1-indexed pages `5..20`; `q007` now uses contiguous `chunk_indices: [106, 107, 108]` across `pages: [13, 14]`; 100% verbatim match (`verbatim_ok=true`). |
| `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json` | Reproducibility manifest without secrets | ✓ VERIFIED | 17 lines; `schema_version="1.0"`, `seed=42`, `source_pdf="assets/Partially_Hybrid_PQC_Auth.pdf"`, `total_chunks_extracted=165`, `num_samples=12`, `generated_at="2026-12-06T17:56:45.666913+00:00"`, zero secrets. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| `src/eval_dataset.py` | `src/config.py` | `from src.config import (...)` | ✓ WIRED | Lines 30-44 import `AVAILABLE_LLM_MODELS`, `DEFAULT_*`, `EVAL_DATASETS_DIR`, `is_api_key_configured`; `gsd-tools verify.key-links` passed. |
| `src/eval_dataset.py` | `src/ingestion.py` | `from src.ingestion import chunk_documents, load_pdf` | ✓ WIRED | Line 45 imports both functions alphabetically per PEP 8 and calls them at lines 182-183 (`gsd-tools verify.key-links` regex expected `load_pdf.*chunk_documents` order, but actual code wiring is complete). |
| `src/eval_dataset.py` | `src/chain.py` | `from src.chain import get_llm` | ✓ WIRED | Line 29 imports `get_llm`, invoked at line 474 with `temperature=DEFAULT_TEMPERATURE`; `gsd-tools verify.key-links` passed. |
| `tests/test_eval_dataset.py` | `src/eval_dataset.py` | `from src.eval_dataset import (...)` | ✓ WIRED | Lines 22-31 import and exercise all public functions, resilience/filter helpers, and WR-01/WR-02 proximity guard; `gsd-tools verify.key-links` passed. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `src/eval_dataset.py` | `chunks` | `src.ingestion.load_pdf` + `chunk_documents` | Yes (165 chunks from `assets/Partially_Hybrid_PQC_Auth.pdf`) | ✓ FLOWING |
| `src/eval_dataset.py` | `records` (`reference_contexts`, `pages`, `chunk_indices`) | `sample_chunk_groups` + `ChatGoogleGenerativeAI.with_structured_output(GeneratedQAItem)` | Yes (12 live grounded QA pairs matching PDF chunks verbatim; max multi-context chunk gap = 1) | ✓ FLOWING |
| `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` | Persisted JSONL rows | `save_qa_dataset` from `generate_eval_dataset` | Yes (12 validated records, reloadable via `load_qa_dataset` & `to_ragas_records`) | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Existing regression suite | `./venv/Scripts/python.exe tests/test_sanity.py` | Exit 0 (`All sanity checks passed successfully!`) | ✓ PASS |
| Phase 2 offline unit suite (with WR-01/WR-02 `[9/9]`) | `./venv/Scripts/python.exe tests/test_eval_dataset.py` | Exit 0 (9/9 tests passed) | ✓ PASS |
| CLI entrypoint without API call | `./venv/Scripts/python.exe -m src.eval_dataset --help` | Exit 0 (prints `--pdf`, `--output`, `--num-samples`, `--seed`, etc.) | ✓ PASS |
| Regenerated dataset verbatim, lineage, proximity & secret check | `./venv/Scripts/python.exe -c "..."` (comparing JSONL vs `load_and_prepare_chunks` + `sample_chunk_groups`) | `total_chunks: 165`, `records: 12`, `verbatim_ok: true`, `lineage_ok: true`, `matches_saved_chunk_indices: true`, `max_multi_gap: 1`, `q007_cis: [106, 107, 108]`, `q007_pages: [13, 14]`, `ragas_ok: true`, `secret_clean: true` | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| EVAL-01 | `02-01-PLAN.md` | Automatically generate synthetic QA evaluation pairs from representative technical PDFs | ✓ SATISFIED (pending UAT Test 2 sign-off on regenerated dataset) | `src/eval_dataset.py` generates 12 grounded QA pairs from `assets/Partially_Hybrid_PQC_Auth.pdf` at `temperature=0.0` with `429`/`PerDay` resilience and chunk-proximity multi-context grouping; 9/9 offline tests green; awaiting final user confirmation in `02-UAT.md` Test 2. |
| EVAL-02 | `02-01-PLAN.md` | Persist synthetic QA datasets in reproducible structured format (JSON/JSONL) retaining source document, 1-indexed page lineage, and question-type metadata | ✓ SATISFIED | `save_qa_dataset` / `load_qa_dataset` / `to_ragas_records` persist atomic UTF-8 JSONL + `.meta.json` with `source`, `file_name`, 1-indexed `page`/`pages`, `chunk_index`/`chunk_indices`, `question_type`, `generation_model`, `seed`. |

**Orphaned requirements:** None (`REQUIREMENTS.md` maps only `EVAL-01` and `EVAL-02` to Phase 2).

### Decision Coverage

`02-CONTEXT.md` decisions `D-01` through `D-08` remain honored (`src/config.py` centralized paths/defaults, `src/ingestion.py` + `src/chain.py` separation, `temperature=0.0`, `is_api_key_configured()` gating, 1-indexed verbatim lineage, PEP 8/type hints/docstrings, atomic commit `49f8e37`, `.gitignore` hygiene). Note: `gsd-tools query check.decision-coverage-verify` returned `skipped: true` (`CONTEXT.md missing`) because the phase file is named `02-CONTEXT.md`.

### Prohibitions Review (PLAN `must_haves.prohibitions`)

1. **`MUST NOT generate reference answers with temperature > 0.0 or invent claims ungrounded in the provided PDF chunks (per D-01)`** — `unverified-prohibition — human review recommended` (judgment-tier). Code enforces `temperature=0.0` (`src/eval_dataset.py:474`) and strict grounding instructions (`lines 403-417`). `02-UAT.md` Test 1 passed on the initial dataset, and all 12 regenerated records (`2026-12-06T17:56:45Z`) cite `[Page X]` matching verbatim excerpts (notably `q011` now covers Major Claim `C1` signature timings), pending final user confirmation of the regenerated dataset in `02-UAT.md` Test 2.
2. **`MUST NOT allow the LLM to rewrite or paraphrase reference_contexts or fabricate 0-indexed/guessed page numbers instead of copying verbatim Document.page_content and 1-indexed Document.metadata (per D-02)`** — Verified in code (`GeneratedQAItem` excludes context/page fields; copied verbatim from `Document` at `lines 580-603`) and empirically (`verbatim_ok=true`, `lineage_ok=true` across all 12 regenerated records).
3. **`MUST NOT misrepresent bibliography/reference-list noise or short boilerplate fragments as substantive technical QA pairs when substantive body chunks exist`** — `unverified-prohibition — human review recommended` (judgment-tier). Automated filtering excludes pure bibliography chunks `109..125`, and the WR-02 fix (`_is_proximate_window`, `_select_multi_context_positions`) eliminated the cross-bibliography gap on `q007` (`chunk_indices: [106, 107, 108]` across `pages: [13, 14]`, `max_multi_gap=1`). However, boundary chunk `108` includes funding acknowledgments followed by `REFERENCES [1]..[2]`, and `02-UAT.md` Test 2 explicitly awaits user confirmation that regenerated `q007` and the regenerated dataset are acceptable for Phase 3.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `src/eval_dataset.py` | 482-500, 563-578, 134-137 | `except ValueError` catches `ValidationError`; `PerDay` exhausted model can be re-queued; `min_chunk_chars <= 0` zero-division guard (`02-REVIEW.md` `WR-03`, `WR-04`, `WR-05`) | ℹ️ Info / Warning | Pre-existing non-blocking edge cases recorded as `open` in `02-REVIEW-DISPOSITION.md` (`WR-01` and `WR-02` are now `fixed`; `0` blockers, `0` debt markers `TBD`/`FIXME`/`XXX`). |

**Anti-patterns:** 0 blockers (`TBD`/`FIXME`/`XXX` = 0, stubs = 0). `WR-01` and `WR-02` from the initial verification report are resolved and covered by regression test `[9/9]`.

### Human Verification Required

### 1. Remediated `q007` & Regenerated Dataset Confirmation (`02-UAT.md` Test 2 / Prohibition #3)

**Test:** Inspect `Partially_Hybrid_PQC_Auth-q007` (`pages: [13, 14]`, `chunk_indices: [106, 107, 108]`) and the regenerated `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` (`q001`–`q012`, `generated_at: 2026-12-06T17:56:45Z`), and confirm disposition of open non-blocking review items (`WR-03`–`WR-06`, `IN-01`–`IN-03`) in `.planning/phases/02-synthetic-qa-dataset-generation/02-REVIEW-DISPOSITION.md`.
**Expected:** Confirm that the remediated `q007` (covering future work directions and funding/acknowledgments on pages 13–14 with zero bibliography-gap bridging) and regenerated 12-sample dataset are acceptable as the Phase 3 RAGAS evaluation baseline, completing `02-UAT.md` Test 2.
**Why human:** `02-UAT.md` Test 2 is pending user response, and judgment-tier prohibitions (#1, #3) require human confirmation of live Gemini sample acceptability for baseline scoring.

### Gaps Summary

All automated and code-level checks pass (`13/13` must-haves verified, `tests/test_sanity.py` 5/5 pass, `tests/test_eval_dataset.py` 9/9 pass including `[9/9]` for `WR-01`/`WR-02`, `12/12` regenerated JSONL samples match source PDF chunks verbatim with `max_multi_gap=1`, `0` blockers, `0` secret leaks). The cross-bibliography bridging gap (`WR-02`) and metadata-key dedup defect (`WR-01`) are closed in `src/eval_dataset.py` (`49f8e37`). Phase status remains `human_needed` solely for the pending final user confirmation in `02-UAT.md` Test 2 on the regenerated `q007` and dataset (and judgment-tier prohibitions #1/#3).

---

_Verified: 2026-12-06T17:59:58Z_
_Verifier: the agent (gsd-verifier)_
