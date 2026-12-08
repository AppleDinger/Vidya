# Roadmap: Vidya

## Milestones

- ✅ **v0.4 Hybrid RAG & MCP Foundation** - Phase 1 (shipped 2026-11-30)
- 🚧 **v0.5 RAGAS Automated Evaluation Pipeline** - Phases 2-4 (in progress)
- 📋 **v0.6 Cloud Deployment & Containerization** - Planned (future)
- 📋 **v0.7 Portfolio Demonstration Asset** - Planned (future)

## Phases

<details>
<summary>✅ v0.4 Hybrid RAG & MCP Foundation (Phase 1) - SHIPPED 2026-11-30</summary>

- [x] **Phase 1: Hybrid Search & Retrieval Augmentation** - BM25 sparse search, Reciprocal Rank Fusion (RRF), FlashRank reranking, Gemini 2.5 migration, rate-limit resilience, and live Q&A + MCP verification (completed 2026-11-30)

### Phase 1: Hybrid Search & Retrieval Augmentation
**Goal**: Deliver Hybrid BM25 + Dense RRF retrieval, FlashRank cross-encoder reranking, Google Gemini 2.5 migration, batched ingestion resilience, and live-verified MCP & Q&A workflows on top of the v0.1.0–v0.3.0 RAG & MCP foundation.
**Depends on**: Nothing (first phase)
**Plans**: 1 plan

Plans:
- [x] 01-01: Hybrid BM25 + RRF + FlashRank reranking, Gemini 2.5 migration, ingestion resilience, and empirical + MCP verification

</details>

### 🚧 v0.5 RAGAS Automated Evaluation Pipeline (In Progress)

**Milestone Goal:** Build an automated RAGAS evaluation, scoring, and CI regression benchmarking pipeline to empirically measure and safeguard Vidya's retrieval and zero-hallucination grounding quality.

- [x] **Phase 2: Synthetic QA Dataset Generation** - Automatic generation of reproducible question-answer-ground-truth pairs from representative technical PDFs (completed 2026-12-07)
- [x] **Phase 3: Automated Scoring Suite** - Empirical RAGAS evaluation of Faithfulness, Answer Relevance, Context Recall, and Context Precision (completed 2026-12-07)
- [x] **Phase 4: Regression Benchmarking** - CI-integrated threshold harness preventing retrieval or grounding degradation during chunking or model updates (completed 2026-12-08)

#### Phase 2: Synthetic QA Dataset Generation
**Goal**: Automatically generate reproducible synthetic question-answer evaluation datasets with page lineage from representative technical PDFs.
**Depends on**: Phase 1
**Requirements**: [EVAL-01, EVAL-02]
**Success Criteria** (what must be TRUE):
  1. Running the dataset generator against a technical PDF (e.g., `assets/Partially_Hybrid_PQC_Auth.pdf`) produces structured question, reference answer, and ground-truth context pairs.
  2. Generated QA artifacts persist cleanly to disk (JSON/JSONL) with source file and 1-indexed page lineage metadata.
  3. Generation handles Gemini rate limits gracefully and runs reproducibly with clear CLI/module entry points.
**Plans:** 1/1 plans complete

Plans:
- [x] 02-01-PLAN.md — Synthetic QA dataset generator (`src/eval_dataset.py`), config defaults (`src/config.py`), offline unit tests (`tests/test_eval_dataset.py`), and live PQC smoke validation

#### Phase 3: Automated Scoring Suite
**Goal**: Empirically evaluate Vidya's responses and retrieved contexts using RAGAS *Faithfulness*, *Answer Relevance*, *Context Recall*, and *Context Precision*.
**Depends on**: Phase 2
**Requirements**: [EVAL-03, EVAL-04]
**Success Criteria** (what must be TRUE):
  1. Evaluation runner executes Vidya's retrieval and synthesis chain over the synthetic QA dataset and computes all four RAGAS metrics.
  2. Output includes per-question diagnostic scores and aggregate summary metrics.
  3. Scoring supports comparing dense-only, hybrid BM25+RRF, and FlashRank-reranked configurations.
**Plans:** 2/2 plans complete

Plans:
**Wave 1**
- [x] 03-01-PLAN.md — Gate & install `ragas>=0.4.0,<0.5.0`, configure Phase 3 paths/constants (`src/config.py`, `.gitignore`), and build end-to-end scoring tracer (`src/eval_scoring.py` + offline `tests/test_eval_scoring.py`)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 03-02-PLAN.md — Expand `src/eval_scoring.py` to 3-mode comparison, multi-level aggregations, Free Tier resilience, and full CLI, plus live PQC baseline scoring run

#### Phase 4: Regression Benchmarking
**Goal**: Establish a CI-integrated regression benchmark harness that blocks retrieval or grounding quality degradation across chunking, prompt, or model updates.
**Depends on**: Phase 3
**Requirements**: [EVAL-05, EVAL-06]
**Success Criteria** (what must be TRUE):
  1. Benchmark harness compares current RAGAS scores against configurable baseline thresholds and exits non-zero on regression.
  2. Automated test/CI workflow executes offline structural checks cleanly without leaking secrets and supports live/manual evaluation runs when `GEMINI_API_KEY` is configured.
  3. Benchmark results and threshold rules are documented for repeatable use prior to `v0.6` deployment.
**Plans**: 2/2 plans complete

Plans:
- [x] 04-02-PLAN.md
- [x] 04-01: TBD

## Progress

**Execution Order:**
Phases execute in numeric order: 2 → 3 → 4

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Hybrid Search & Retrieval Augmentation | v0.4 | 1/1 | Complete | 2026-11-30 |
| 2. Synthetic QA Dataset Generation | v0.5 | 1/1 | Complete    | 2026-12-07 |
| 3. Automated Scoring Suite | v0.5 | 2/2 | Complete    | 2026-12-07 |
| 4. Regression Benchmarking | v0.5 | 2/2 | Complete    | 2026-12-08 |
