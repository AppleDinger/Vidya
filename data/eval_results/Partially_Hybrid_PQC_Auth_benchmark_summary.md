# Vidya Regression Benchmark Summary

**Overall Verdict:** **PASS** (12/12 checks passed)

- **Candidate Report:** `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json`
- **Baseline Report:** `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json`
- **Generated At:** `2026-12-08T12:40:08.990196+00:00`
- **Max Regression Delta:** `0.0500`
- **Min Valid Ratio:** `0.7500`

## Per-Mode Threshold & Baseline Comparison

| Mode | Metric | Actual | Threshold | Baseline | Delta | Status |
|------|--------|--------|-----------|----------|-------|--------|
| `dense_only` | `faithfulness` | 0.9167 | 0.8500 | 0.9167 | +0.0000 | PASS |
| `dense_only` | `answer_relevancy` | 0.7918 | 0.7500 | 0.7918 | +0.0000 | PASS |
| `dense_only` | `context_recall` | 0.8333 | 0.7500 | 0.8333 | +0.0000 | PASS |
| `dense_only` | `context_precision` | 0.6181 | 0.5500 | 0.6181 | +0.0000 | PASS |
| `hybrid_rrf` | `faithfulness` | 1.0000 | 0.9000 | 1.0000 | +0.0000 | PASS |
| `hybrid_rrf` | `answer_relevancy` | 0.8646 | 0.8000 | 0.8646 | +0.0000 | PASS |
| `hybrid_rrf` | `context_recall` | 0.9167 | 0.8500 | 0.9167 | +0.0000 | PASS |
| `hybrid_rrf` | `context_precision` | 0.7060 | 0.6500 | 0.7060 | +0.0000 | PASS |
| `hybrid_reranked` | `faithfulness` | 0.9722 | 0.9000 | 0.9722 | +0.0000 | PASS |
| `hybrid_reranked` | `answer_relevancy` | 0.8794 | 0.8000 | 0.8794 | +0.0000 | PASS |
| `hybrid_reranked` | `context_recall` | 0.9545 | 0.8500 | 0.9545 | +0.0000 | PASS |
| `hybrid_reranked` | `context_precision` | 0.7955 | 0.7000 | 0.7955 | +0.0000 | PASS |
