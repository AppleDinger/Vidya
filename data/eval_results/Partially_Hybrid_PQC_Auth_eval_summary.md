# Vidya Automated RAGAS Evaluation Summary

- **Dataset:** `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`
- **Source PDF:** `assets/Partially_Hybrid_PQC_Auth.pdf`
- **Judge Model:** `gemini-2.5-flash`
- **Embedding Model:** `models/gemini-embedding-001`
- **Retrieval K:** `4`
- **Modes Evaluated:** `dense_only, hybrid_rrf, hybrid_reranked`
- **Generated At:** `2026-12-07T17:56:37.246088+00:00`

## Mode Comparison

| Mode | Faithfulness | Answer Relevancy | Context Recall | Context Precision | Valid / Failed |
|------|--------------|------------------|----------------|-------------------|----------------|
| `dense_only` | 0.9167 | 0.7918 | 0.8333 | 0.6181 | 48 / 0 |
| `hybrid_rrf` | 1.0000 | 0.8646 | 0.9167 | 0.7060 | 48 / 0 |
| `hybrid_reranked` | 0.9722 | 0.8794 | 0.9545 | 0.7955 | 45 / 3 |

## Delta vs `dense_only`

| Mode | Faithfulness Δ | Answer Relevancy Δ | Context Recall Δ | Context Precision Δ |
|------|----------------|--------------------|------------------|---------------------|
| `dense_only` | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| `hybrid_rrf` | +0.0833 | +0.0728 | +0.0833 | +0.0880 |
| `hybrid_reranked` | +0.0556 | +0.0877 | +0.1212 | +0.1774 |

## Per-Question-Type Breakdown

| Mode | Question Type | Faithfulness | Answer Relevancy | Context Recall | Context Precision |
|------|---------------|--------------|------------------|----------------|-------------------|
| `dense_only` | `multi_context_reasoning` | 1.0000 | 0.8302 | 0.7500 | 0.6250 |
| `dense_only` | `single_hop_factual` | 1.0000 | 0.8988 | 1.0000 | 0.9375 |
| `dense_only` | `technical_definition` | 0.7500 | 0.6464 | 0.7500 | 0.2917 |
| `hybrid_rrf` | `multi_context_reasoning` | 1.0000 | 0.8571 | 0.7500 | 0.5000 |
| `hybrid_rrf` | `single_hop_factual` | 1.0000 | 0.8885 | 1.0000 | 0.7917 |
| `hybrid_rrf` | `technical_definition` | 1.0000 | 0.8481 | 1.0000 | 0.8264 |
| `hybrid_reranked` | `multi_context_reasoning` | 0.9167 | 0.8742 | 0.8750 | 0.4375 |
| `hybrid_reranked` | `single_hop_factual` | 1.0000 | 0.8814 | 1.0000 | 1.0000 |
| `hybrid_reranked` | `technical_definition` | 1.0000 | 0.8832 | 1.0000 | 1.0000 |

## Lowest-Scoring & Diagnostic Samples

| Mode | Sample ID | Question Type | Mean Score | Error |
|------|-----------|---------------|------------|-------|
| `dense_only` | `Partially_Hybrid_PQC_Auth-q010` | `technical_definition` | 0.0000 | - |
| `dense_only` | `Partially_Hybrid_PQC_Auth-q008` | `multi_context_reasoning` | 0.5849 | - |
| `dense_only` | `Partially_Hybrid_PQC_Auth-q007` | `multi_context_reasoning` | 0.6992 | - |
| `hybrid_rrf` | `Partially_Hybrid_PQC_Auth-q008` | `multi_context_reasoning` | 0.5880 | - |
| `hybrid_rrf` | `Partially_Hybrid_PQC_Auth-q007` | `multi_context_reasoning` | 0.6010 | - |
| `hybrid_rrf` | `Partially_Hybrid_PQC_Auth-q011` | `technical_definition` | 0.8459 | - |
| `hybrid_reranked` | `Partially_Hybrid_PQC_Auth-q007` | `multi_context_reasoning` | 0.5994 | - |
| `hybrid_reranked` | `Partially_Hybrid_PQC_Auth-q008` | `multi_context_reasoning` | 0.6451 | - |
| `hybrid_reranked` | `Partially_Hybrid_PQC_Auth-q003` | `multi_context_reasoning` | 0.9101 | - |
