---
phase: 02-synthetic-qa-dataset-generation
reviewed: 2026-12-06T00:44:00Z
depth: standard
files_reviewed: 5
files_reviewed_list:
  - data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl
  - data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.meta.json
  - src/config.py
  - src/eval_dataset.py
  - tests/test_eval_dataset.py
findings:
  critical: 0
  warning: 6
  info: 3
  total: 9
  necessity: 0
status: issues_found
---

# Phase 2: Code Review Report

**Reviewed:** 2026-12-06T00:44:00Z
**Depth:** standard
**Files Reviewed:** 5
**Status:** issues_found

## Summary

Reviewed the Phase 2 synthetic QA dataset generation module (`src/eval_dataset.py`), configuration updates (`src/config.py`), offline verification suite (`tests/test_eval_dataset.py`), and generated evaluation artifacts (`data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` and `.meta.json`) at `standard` depth, cross-referencing `src/chain.py` and `src/ingestion.py`.

Overall, the module provides clean atomic persistence (`tempfile` + `os.fsync` + `os.replace`), explicit prompt-injection framing, RAGAS `SingleTurnSample` projection, and zero leaked secrets in the generated artifacts (all 12 JSONL samples validate cleanly against `QASampleRecord` and match `.meta.json`). However, adversarial review surfaced **6 Warnings** and **3 Info** items:

- **Sampling & Multi-Context Defects (`src/eval_dataset.py`):** `sample_chunk_groups` deduplicates by `doc.metadata.get("chunk_index", 1)` instead of pool position (dropping samples when `chunk_index` is missing or duplicated), and builds `multi_context_reasoning` windows by indexing into the post-filter `pool` without checking chunk proximity—which already caused `Partially_Hybrid_PQC_Auth-q007` (`chunk_indices: [108, 126, 127]`) to stitch funding acknowledgements on page 14 together with Appendix A definitions on page 15 across 17 filtered bibliography chunks.
- **Retry & Fallback Edge Cases (`src/eval_dataset.py`):** `_invoke_structured_with_resilience` treats `pydantic.ValidationError` (a `ValueError` subclass) as non-retryable, uses `assert last_exc is not None` (which raises `AssertionError` if `max_retries <= 0`), and `generate_eval_dataset` re-orders `AVAILABLE_LLM_MODELS` in a way that retries previously exhausted `PerDay` models.
- **Boundary & Env Handling (`src/eval_dataset.py`, `src/config.py`):** `_is_low_signal_chunk` divides by zero when `min_chunk_chars <= 0` on empty/whitespace text, and `src/config.py` short-circuits on whitespace `GEMINI_API_KEY` or empty `GEMINI_MODEL_NAME` / `GEMINI_EMBEDDING_MODEL` env vars.

Necessity review (`.agents/gsd-core/references/necessity-review.md`) was applied and found **0** necessity defects after accounting for trust-boundary and defense-in-depth rules.

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: `sample_chunk_groups` deduplicates by `chunk_index` metadata instead of pool position, dropping samples when `chunk_index` is absent or duplicated

**File:** `src/eval_dataset.py:281-288`
**Issue:** `seen_chunk_keys` keys on `tuple(int(doc.metadata.get("chunk_index", 1)) for doc in selected_docs)`. If a caller passes `Document` chunks without `chunk_index` metadata (e.g., page-level docs from `load_pdf` or custom `Document`s) or concatenated chunks from multiple PDFs where `chunk_index` resets to `1`, every single-chunk sample hashes to `(1,)` and collides after the first sample, silently dropping remaining samples. Additionally, `multi_count` is incremented at line 277 before checking `seen_chunk_keys`, so a collided multi-context window skews subsequent `span` alternation even when it falls back to single-hop.
**Fix:**
```python
        if target_type == "multi_context_reasoning":
            span = 3 if (len(pool) >= 3 and multi_count % 2 == 1) else 2
            start_pos = min(anchor_pos, len(pool) - span)
            selected_positions = tuple(range(start_pos, start_pos + span))
        else:
            selected_positions = (anchor_pos,)

        if selected_positions in seen_chunk_keys:
            selected_positions = (anchor_pos,)
            target_type = "single_hop_factual"
            if selected_positions in seen_chunk_keys:
                continue
        elif target_type == "multi_context_reasoning":
            multi_count += 1

        seen_chunk_keys.add(selected_positions)
        groups.append(([pool[pos] for pos in selected_positions], target_type))
```

### WR-02: `multi_context_reasoning` windows ignore original `chunk_index` gaps, pairing unrelated sections across filtered bibliography blocks

**File:** `src/eval_dataset.py:273-276`
**Issue:** `selected_docs = [pool[pos] for pos in range(start_pos, start_pos + span)]` slices contiguous entries from the *filtered* `pool` without checking whether those chunks were adjacent or near each other in the source document. When `_is_low_signal_chunk` removes a multi-chunk bibliography section, unrelated sections before and after it become adjacent in `pool`. This defect is directly observable in `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl:7` (`Partially_Hybrid_PQC_Auth-q007`), which combines `chunk_indices: [108, 126, 127]` across `pages: [14, 15]` (skipping 17 filtered reference chunks `109..125`) and generates an artificial compound question joining funding acknowledgements with Appendix A cryptographic definitions.
**Fix:** Enforce a maximum `chunk_index` gap (or page proximity) across chunks in a multi-context window, falling back to a single-chunk question type if no proximate neighbor exists:
```python
        if target_type == "multi_context_reasoning":
            span = 3 if (len(pool) >= 3 and multi_count % 2 == 1) else 2
            start_pos = min(anchor_pos, len(pool) - span)
            candidate_docs = [pool[pos] for pos in range(start_pos, start_pos + span)]
            c_indices = [int(d.metadata.get("chunk_index", i)) for i, d in enumerate(candidate_docs)]
            max_gap = max((b - a for a, b in zip(c_indices, c_indices[1:])), default=1)
            if max_gap <= 2:
                selected_docs = candidate_docs
                multi_count += 1
            else:
                selected_docs = [pool[anchor_pos]]
                target_type = "single_hop_factual"
```

### WR-03: `except ValueError: raise` aborts retries on `pydantic.ValidationError`, and `assert last_exc is not None` breaks for `max_retries <= 0`

**File:** `src/eval_dataset.py:404-427`
**Issue:** Two defects in `_invoke_structured_with_resilience`:
1. In Pydantic v2, `pydantic.ValidationError` is a subclass of `ValueError`. If `structured_llm.invoke(prompt)` returns `None` or malformed output (e.g., truncated JSON from a transient backend failure), `_validate_generated_qa_item` raises `ValidationError`, which hits `except ValueError: raise` on line 408 and immediately aborts without retrying or rotating to fallback models.
2. Line 426 relies on `assert last_exc is not None`. Passing `max_retries <= 0` skips the `for attempt in range(max_retries)` loop and raises `AssertionError` (or `TypeError` under `python -O` when assertions are stripped and `raise None` executes).
**Fix:** Validate `max_retries >= 1`, distinguish empty-field validation from transient `ValidationError`, and replace the `assert` with an explicit runtime guard:
```python
    if max_retries < 1:
        raise ValueError("max_retries must be at least 1.")
    ...
        for attempt in range(max_retries):
            try:
                raw_result = structured_llm.invoke(prompt)
                return _validate_generated_qa_item(raw_result), candidate_model
            except EmptyGeneratedQAError:
                raise
            except Exception as exc:
                ...
    if last_exc is None:
        raise RuntimeError("No candidate LLM models were available for invocation.")
    raise last_exc
```

### WR-04: Exhausted `PerDay` models are re-queued and retried on later samples

**File:** `src/eval_dataset.py:389-393, 489-504`
**Issue:** `generate_eval_dataset` sets `active_model = used_model` after each sample, and `_invoke_structured_with_resilience` builds `candidates = list(dict.fromkeys([model_name, *AVAILABLE_LLM_MODELS]))`. When `AVAILABLE_LLM_MODELS[0]` (`gemini-2.5-flash`) hits a `PerDay` quota limit on sample 1 and rotates to `AVAILABLE_LLM_MODELS[1]` (`gemini-3-flash-preview`), a subsequent failure on `gemini-3-flash-preview` constructs `["gemini-3-flash-preview", "gemini-2.5-flash", "gemini-flash-latest"]`, retrying the already-exhausted `gemini-2.5-flash` before advancing to `gemini-flash-latest`.
**Fix:** Track `exhausted_models: set[str]` across samples in `generate_eval_dataset` (recording any model that fails with `is_daily_limit`) and filter those models out of `candidates` on subsequent invocations.

### WR-05: Potential `ZeroDivisionError` in `_is_low_signal_chunk` when `min_chunk_chars <= 0`

**File:** `src/eval_dataset.py:133-138`
**Issue:** When `min_chunk_chars <= 0` is passed (for example via `--min-chunk-chars 0` on the CLI or directly to `sample_chunk_groups(..., min_chunk_chars=0)`), a whitespace-only `Document` produces `text = ""` with `len(text) == 0`. Since `0 < 0` is `False`, execution proceeds to `sum(1 for ch in text if ch.isalnum()) / len(text)` on line 137 and raises `ZeroDivisionError`.
**Fix:**
```python
    text = (doc.page_content or "").strip()
    if not text or len(text) < min_chunk_chars:
        return True
```

### WR-06: Whitespace `GEMINI_API_KEY` or empty `GEMINI_MODEL_NAME` / `GEMINI_EMBEDDING_MODEL` env vars break fallback defaults

**File:** `src/config.py:30, 47-56, 87-89`
**Issue:**
1. In `GEMINI_API_KEY` (line 30) and `get_active_api_key()` (line 89), `os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")` evaluates to `"   "` when `GEMINI_API_KEY` is set to whitespace, short-circuiting the `or` before checking `GOOGLE_API_KEY` and returning `""` after `.strip()`.
2. At lines 47 and 55, `os.getenv("GEMINI_MODEL_NAME", "gemini-2.5-flash").strip()` returns `""` if `GEMINI_MODEL_NAME=""` is present in `.env` or the process environment (`os.getenv` only applies its fallback when the variable is unset, not when it is an empty string).
**Fix:**
```python
def get_active_api_key() -> str:
    """Returns the active Gemini or Google API key from environment."""
    return (
        (os.getenv("GEMINI_API_KEY") or "").strip()
        or (os.getenv("GOOGLE_API_KEY") or "").strip()
        or GEMINI_API_KEY.strip()
    )

_raw_llm = (os.getenv("GEMINI_MODEL_NAME") or "").strip() or "gemini-2.5-flash"
_raw_embed = (os.getenv("GEMINI_EMBEDDING_MODEL") or "").strip() or "models/gemini-embedding-001"
```

## Info

### IN-01: Generated `question_type` is not checked against `target_question_type` or excerpt count

**File:** `src/eval_dataset.py:519`
**Issue:** `_build_qa_prompt` instructs the LLM to produce `target_question_type`, yet `QASampleRecord` stores `generated.question_type` without verifying that a `multi_context_reasoning` sample actually used `>= 2` chunks or matched the requested stratification target (and in `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl:11`, VM login instructions are labeled `technical_definition`).
**Fix:** Either enforce `generated.question_type == target_question_type` (or validate `len(chunk_group) >= 2` for `multi_context_reasoning`) or record `target_question_type` separately if LLM self-classification is desired.

### IN-02: Secret-key `.pop()` loop in `save_qa_dataset` acts on an unserialized intermediate dictionary

**File:** `src/eval_dataset.py:603-630`
**Issue:** Lines 604–605 pop credential keys from `base_meta`, but `manifest` (lines 607–630) constructs a new dict from an explicit 13-key allowlist and never unpacks `base_meta`. Consequently, the `.pop()` loop has no observable runtime effect (and `tests/test_eval_dataset.py:442,448` passes regardless of lines 604–605).
**Fix:** Keep the explicit allowlist in `manifest` and add a brief comment noting that lines 604–605 are retained as defense-in-depth in case `base_meta` keys are ever forwarded.

### IN-03: Direct test runner swallows assertion tracebacks on failure

**File:** `tests/test_eval_dataset.py:504-506`
**Issue:** Catching `Exception as exc` and printing only `f"\nEvaluation dataset test failed: {exc}"` discards the stack trace and line number—and prints an empty message whenever an `assert` without a custom string fails.
**Fix:** Call `traceback.print_exc()` inside the `except Exception` handler before `sys.exit(1)`.

---

_Reviewed: 2026-12-06T00:44:00Z_
_Reviewer: the agent (gsd-code-reviewer)_
_Depth: standard_
