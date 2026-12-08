# Requirements: Vidya

**Defined:** 2026-12-06
**Core Value:** Verifiable, citation-backed document intelligence with zero hallucination.

## v0.5 Requirements

Requirements for the `v0.5` **RAGAS Automated Evaluation Pipeline** milestone. Each maps to a `v0.5` roadmap phase.

### Synthetic QA Dataset Generation

- [x] **EVAL-01**: System automatically generates synthetic question-answer-ground-truth evaluation pairs from representative technical PDFs (e.g., `assets/Partially_Hybrid_PQC_Auth.pdf`).
- [x] **EVAL-02**: Generated synthetic QA datasets persist in a reproducible structured format (JSON/JSONL) retaining source document name, 1-indexed page lineage, and question-type metadata.

### Automated Scoring Suite

- [x] **EVAL-03**: Automated evaluation runner computes RAGAS *Faithfulness*, *Answer Relevance*, *Context Recall*, and *Context Precision* scores against Vidya's retrieval and Gemini synthesis pipeline.
- [x] **EVAL-04**: Evaluation suite produces per-sample diagnostics and aggregate score summaries supporting comparison across retrieval modes (dense-only vs. hybrid BM25+RRF vs. FlashRank reranked).

### Regression Benchmarking

- [x] **EVAL-05**: Regression benchmark harness enforces configurable minimum RAGAS metric thresholds to detect retrieval or grounding degradation across chunking, prompt, or model changes.
- [x] **EVAL-06**: CI-integrated test/benchmark workflow runs deterministic offline validation plus threshold checks and reports clear pass/fail exit codes.

## Future Requirements

Deferred beyond `v0.5` per `PROGRESS.md` roadmap:

### Cloud Deployment & Containerization (`v0.6`)

- **DEPLOY-01**: Live Streamlit Community Cloud deployment with encrypted secret management for `GEMINI_API_KEY`.
- **DEPLOY-02**: Production-ready `Dockerfile` and `docker-compose.yml` for isolated containerized deployment.

### Portfolio Demonstration Asset (`v0.7`)

- **PORT-01**: High-resolution interactive video walkthrough demonstrating zero-hallucination `[Page X]` citations and collapsible chunk/score auditing.
- **PORT-02**: Recruiter showcase featuring architecture diagrams, RAGAS performance benchmarks, and portfolio highlights.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Non-deterministic generation (`temperature > 0`) | Violates Vidya's zero-hallucination mandate |
| Cloud hosting & Docker packaging in `v0.5` | Scoped to `v0.6` milestone after evaluation baselines exist |
| Recorded demo & showcase publishing in `v0.5` | Scoped to `v0.7` milestone after benchmarks are captured |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| EVAL-01 | Phase 2 | Complete |
| EVAL-02 | Phase 2 | Complete |
| EVAL-03 | Phase 3 | Complete |
| EVAL-04 | Phase 3 | Complete |
| EVAL-05 | Phase 4 | Complete |
| EVAL-06 | Phase 4 | Complete |

**Coverage:**
- v0.5 requirements: 6 total
- Mapped to phases: 6
- Unmapped: 0 ✓

---
*Requirements defined: 2026-12-06*
*Last updated: 2026-12-06 after syncing v0.4 completion and v0.5 scope from PROGRESS.md*
