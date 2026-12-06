---
phase: 02
review: 02-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "`sample_chunk_groups` deduplicates by `chunk_index` metadata instead of pool position, dropping samples when `chunk_index` is absent or duplicated"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "`multi_context_reasoning` windows ignore original `chunk_index` gaps, pairing unrelated sections across filtered bibliography blocks"
  - id: WR-03
    severity: warning
    disposition: open
    title: "`except ValueError: raise` aborts retries on `pydantic.ValidationError`, and `assert last_exc is not None` breaks for `max_retries <= 0`"
  - id: WR-04
    severity: warning
    disposition: open
    title: "Exhausted `PerDay` models are re-queued and retried on later samples"
  - id: WR-05
    severity: warning
    disposition: open
    title: "Potential `ZeroDivisionError` in `_is_low_signal_chunk` when `min_chunk_chars <= 0`"
  - id: WR-06
    severity: warning
    disposition: open
    title: "Whitespace `GEMINI_API_KEY` or empty `GEMINI_MODEL_NAME` / `GEMINI_EMBEDDING_MODEL` env vars break fallback defaults"
  - id: IN-01
    severity: info
    disposition: open
    title: "Generated `question_type` is not checked against `target_question_type` or excerpt count"
  - id: IN-02
    severity: info
    disposition: open
    title: "Secret-key `.pop()` loop in `save_qa_dataset` acts on an unserialized intermediate dictionary"
  - id: IN-03
    severity: info
    disposition: open
    title: "Direct test runner swallows assertion tracebacks on failure"
open: 7
total: 9
recorded: 2026-12-06T17:58:00.000Z
---

# Phase 02: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | src/eval_dataset.py (pool-position dedup + multi_count ordering) |
| WR-02 | warning | fixed | src/eval_dataset.py (_is_proximate_window + _select_multi_context_positions) |
| WR-03 | warning | open | - |
| WR-04 | warning | open | - |
| WR-05 | warning | open | - |
| WR-06 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
