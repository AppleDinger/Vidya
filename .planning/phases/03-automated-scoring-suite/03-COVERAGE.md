---
phase: 03-automated-scoring-suite
status: complete
updated: 2026-12-08
---

# Phase 03 API Coverage Matrix

External API and framework integration surface for Phase 03 (`src/eval_scoring.py`, `src/config.py`).

| Capability | Decision | Reason |
|---|---|---|
| RAGAS `ragas.evaluate()` (`EvaluationDataset`, `SingleTurnSample`, `RunConfig`) | INTEGRATE | Core automated scoring engine (`EVAL-03`, `EVAL-04`, D-01, D-03). |
| RAGAS `ragas.metrics` (4 reference-grounded metrics) | INTEGRATE | Required 4 reference-grounded evaluation metrics (`EVAL-03`, D-02). |
| RAGAS wrappers (`LangchainLLMWrapper`, `LangchainEmbeddingsWrapper`) | INTEGRATE | Adapts Vidya LangChain Gemini judge LLM and embeddings for RAGAS 0.4.4 (`D-02`, `D-04`). |
| RAGAS `ragas.testset.TestsetGenerator` | OPT-OUT | Opted out in Phase 2 in favor of lineage-preserving structured Gemini QA synthesis. |
| RAGAS `ragas.metrics.collections` v1.0 metrics | OPT-OUT | Incompatible with `ragas.evaluate()` `Metric` base-class in `ragas==0.4.4` (03-RESEARCH Pitfall 1). |
| Google Gemini LLM (`langchain-google-genai` via `get_llm()`) | INTEGRATE | Single-turn RAG inference (`chat_history=[]`) and RAGAS judge scoring with Free Tier retry and `AVAILABLE_LLM_MODELS` rotation (`D-03`, `D-04`). |
| Google Gemini Embeddings (`models/gemini-embedding-001` via `get_embeddings()`) | INTEGRATE | Builds/queries isolated `data/eval_chroma_db/` index and computes `AnswerRelevancy` similarity (`D-02`, `D-05`). |
| Google Gemini `n > 1` multi-candidate completions (`strictness > 1`) | OPT-OUT | `gemini-2.5-flash` rejects `n > 1` (`Multiple candidates is not enabled`); `AnswerRelevancy(strictness=1)` used (`03-02-SUMMARY.md`). |
| ChromaDB (`langchain-chroma` isolated eval vectorstore) | INTEGRATE | Isolated `data/eval_chroma_db/` evaluation vectorstore with `.eval_index_meta.json` reuse guard (`D-05`). |
