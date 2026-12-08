# Software Requirements Specification (SRS) — Vidya

**Project:** Vidya (विद्या) — Document Intelligence & Conversational RAG Platform  
**Version Baseline:** `v0.5.0` (Phases 1–4 Complete)  
**Target Audience:** Technical Recruiters, AI Engineering Teams, External LLM Agents (Cursor / Claude Desktop)  
**Last Synced:** 2026-12-08 (Post-Phase 4: Regression Benchmarking)

---

## 1. Introduction

### 1.1 Purpose
This Software Requirements Specification (SRS) defines the functional requirements, system architecture, non-functional constraints, and milestone roadmap for **Vidya**. It replaces the legacy `PROGRESS.md` tracker; release history and per-phase change logs are maintained in [CHANGELOG.md](CHANGELOG.md).

### 1.2 Product Scope & Core Value
Vidya transforms dense, multi-page technical PDFs into an interactive, multi-turn knowledge base with hybrid lexical + semantic retrieval, cross-encoder reranking, verifiable `[Page X]` citations, Model Context Protocol (MCP) interoperability, and an automated RAGAS evaluation pipeline.

**Core Value:** Verifiable, citation-backed document intelligence with strict anti-hallucination guardrails — every claim is grounded in retrieved chunks with auditable page lineage, or explicitly declined when context is insufficient.

---

## 2. System Architecture & Technology Stack

### 2.1 Module Boundaries
Vidya enforces strict separation of concerns across its Python modules:

| Module / Entry Point | Responsibility |
|---|---|
| `app.py` | Streamlit conversational UI, sidebar model/retrieval controls, and collapsible source/score inspector (`render_source_chunks`). |
| `src/config.py` | Centralized hyperparameters, directory paths (`CHROMA_DIR`, `EVAL_DATASETS_DIR`, `EVAL_RESULTS_DIR`, `EVAL_CHROMA_DIR`), model defaults/aliases, and API key validation (`is_api_key_configured`, `get_active_api_key`). |
| `src/ingestion.py` | PDF loading (`PyPDFLoader` with 1-indexed page normalization), semantic chunking (`RecursiveCharacterTextSplitter`), ChromaDB persistence, batched ingestion (`batch_size=80`), `_ResilientGoogleEmbeddings`, and `get_all_documents_from_vectorstore`. |
| `src/chain.py` | History-aware query reformulation, `build_hybrid_retriever` (ChromaDB + `BM25Retriever` RRF + `FlashrankRerank`), `build_rag_chain`, and deterministic `temperature=0.0` citation prompting. |
| `src/mcp_server.py` | Stdio Model Context Protocol server (`FastMCP` / `MCPServer`) exposing `search_documents` and `list_indexed_documents`. |
| `src/eval_dataset.py` | Deterministic, lineage-preserving synthetic QA dataset generator (`QASampleRecord`, `load_qa_dataset`, `to_ragas_records`, `_atomic_write_text`) and CLI. |
| `src/eval_scoring.py` | Automated 3-mode RAGAS evaluation suite (`ragas.evaluate()`), isolated eval ChromaDB manager (`ensure_eval_vectorstore`), multi-level aggregations, Free Tier resilience, and atomic JSON/Markdown reporting. |
| `src/eval_benchmark.py` | Regression benchmark harness (`BenchmarkReport`, `evaluate_benchmark`, `render_benchmark_markdown`) enforcing calibrated per-mode floors, relative-drop delta, and `min_valid_ratio` gating with optional `--live` delegation and CI exit codes. |

### 2.2 Default Technology Stack
- **Runtime:** Python 3.10+
- **Frontend:** Streamlit
- **Orchestration & Retrieval:** LangChain (`1.x` / `langchain_classic` compat), ChromaDB (`langchain-chroma`), `rank_bm25`, `flashrank` (`ms-marco-MiniLM-L-12-v2`)
- **LLM & Embeddings:** Google Gemini (`gemini-2.5-flash` default; `gemini-3.1-pro-preview`, `gemini-2.5-flash-lite` selectable) and `models/gemini-embedding-001` via `langchain-google-genai`
- **Interoperability:** `mcp[cli]` (`FastMCP` / `MCPServer` across `mcp` 1.x and 2.x)
- **Evaluation:** `ragas>=0.4.0,<0.5.0` (`0.4.4`), Pydantic v2

---

## 3. Functional Requirements

### 3.1 Document Ingestion & Indexing (`v0.1.0`–`v0.4.0` — Implemented)
- **FR-01 (PDF Loading & Lineage):** System loads PDFs via `PyPDFLoader`, normalizing page numbers to 1-indexed integers and attaching `source`, `file_name`, `page`, and `chunk_index` metadata.
- **FR-02 (Semantic Chunking):** System splits documents using `RecursiveCharacterTextSplitter` (`chunk_size=1000`, `chunk_overlap=200`) to preserve paragraph continuity across chunk boundaries.
- **FR-03 (Persistent Vector Storage & Quota Resilience):** System persists embeddings (`models/gemini-embedding-001`) to ChromaDB (`data/chroma_db/`) using batched ingestion (`batch_size=80`) with `429` backoff and `_ResilientGoogleEmbeddings` retry logic for transient `500`/`429` errors.

### 3.2 Hybrid Retrieval & Grounded Generation (`v0.1.0`–`v0.4.0` — Implemented)
- **FR-04 (Hybrid Lexical + Semantic Search):** System reconstructs `BM25Retriever` from persisted ChromaDB chunks (`get_all_documents_from_vectorstore`) and merges sparse lexical and dense semantic candidates via `EnsembleRetriever` using Reciprocal Rank Fusion (RRF).
- **FR-05 (Cross-Encoder Reranking):** System refines RRF candidates via `ContextualCompressionRetriever` + `FlashrankRerank` (`ms-marco-MiniLM-L-12-v2`), surfacing `relevance_score` metadata.
- **FR-06 (Conversational Grounding & Anti-Hallucination):** System reformulates multi-turn queries (`create_history_aware_retriever`), enforces `temperature=0.0`, requires inline `[Page X]` citations, and emits an explicit insufficient-context fallback when evidence is absent.

### 3.3 User & Agent Interfaces (`v0.1.0`–`v0.4.0` — Implemented)
- **FR-07 (Streamlit Chat & Source Inspector):** `app.py` provides conversational chat, model switching, hybrid/reranker toggles, RRF weight slider, and collapsible expanders showing raw chunks, page numbers, and `Rerank Score` badges.
- **FR-08 (Model Context Protocol Server):** `src/mcp_server.py` exposes `search_documents(query, k=4, use_hybrid=True, use_reranker=True)` and `list_indexed_documents` over stdio, compatible with Cursor and Claude Desktop (`mcp_config.json.example`).

### 3.4 Automated RAGAS Evaluation Pipeline (`v0.5.0` — Implemented)
- **FR-09 (`EVAL-01`, `EVAL-02` — Synthetic QA Dataset Generation, Implemented):** `src/eval_dataset.py` deterministically samples page-stratified and proximate multi-context chunks (excluding low-signal/bibliography blocks), synthesizes structured QA pairs (`single_hop_factual`, `multi_context_reasoning`, `technical_definition`) at `temperature=0.0`, and atomically persists UTF-8 JSONL + `.meta.json` manifests with `to_ragas_records()` projection.
- **FR-10 (`EVAL-03`, `EVAL-04` — Automated Scoring Suite, Implemented):** `src/eval_scoring.py` evaluates single-turn RAG responses across `dense_only`, `hybrid_rrf`, and `hybrid_reranked` modes using an isolated `data/eval_chroma_db/` index (`.eval_index_meta.json` reuse guard) and RAGAS 0.4.4 (`Faithfulness`, `AnswerRelevancy(strictness=1)`, `ContextRecall`, `ContextPrecision`), computing per-mode stats, deltas vs. `dense_only`, per-`question_type` breakdowns, and lowest-scoring diagnostics persisted atomically as secret-free JSON (`allow_nan=False`) and Markdown.
- **FR-11 (`EVAL-05`, `EVAL-06` — CI Regression Benchmarking, Implemented):** `src/eval_benchmark.py` enforces calibrated per-mode `DEFAULT_EVAL_THRESHOLDS`, relative-drop regression delta (`DEFAULT_EVAL_MAX_REGRESSION_DELTA = 0.05`), and metric validity ratio (`DEFAULT_EVAL_MIN_VALID_RATIO = 0.75`) against Phase 3 baseline reports (or `--live` `run_evaluation()` runs), persisting atomic JSON/Markdown benchmark reports and integrating with `.github/workflows/eval_ci.yml` for deterministic `push`/`pull_request` offline CI and secret-guarded `workflow_dispatch` live runs.

### 3.5 Cloud Deployment & Portfolio Assets (`v0.6.0`–`v0.7.0` — Planned)
- **FR-12 (`DEPLOY-01`, `DEPLOY-02` — Cloud Deployment & Containerization, `v0.6.0`):**
  - Live Streamlit Community Cloud deployment with encrypted secret management for `GEMINI_API_KEY`.
  - Production-ready `Dockerfile` and `docker-compose.yml` for isolated containerized deployment.
- **FR-13 (`PORT-01`, `PORT-02` — Portfolio Demonstration Asset, `v0.7.0`):**
  - High-resolution interactive video walkthrough demonstrating zero-hallucination `[Page X]` citations and collapsible chunk/score auditing.
  - Recruiter showcase featuring architecture diagrams, RAGAS performance benchmarks, and portfolio highlights.

---

## 4. Non-Functional Requirements & Constraints

- **NFR-01 (Zero Hallucination):** `temperature` must remain `0.0`; answers must cite `[Page X]` or decline when context is insufficient. Non-deterministic generation (`temperature > 0`) is out of scope.
- **NFR-02 (Secrets & Data Hygiene):** `.env`, API keys (`AIza...`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`), `data/chroma_db/`, and `data/eval_chroma_db/` must never be committed to git. All GenAI/RAGAS entry points must gate on `is_api_key_configured()` before external calls, and persisted diagnostic errors must redact credential patterns.
- **NFR-03 (Free Tier Resilience):** Ingestion and evaluation pipelines must pace requests, apply bounded exponential backoff on transient `429`/`500`/`503`/`RESOURCE_EXHAUSTED` errors, and rotate across `AVAILABLE_LLM_MODELS` on `PerDay`/`RequestsPerDay` quota exhaustion.
- **NFR-04 (Atomic & Strict Persistence):** Evaluation datasets and reports must be written atomically (`NamedTemporaryFile` + `os.fsync` + `os.replace`) with UTF-8 encoding and `allow_nan=False`.
- **NFR-05 (Offline Testability):** Core modules must be verifiable via fast offline test suites (`tests/test_sanity.py`, `tests/test_eval_dataset.py`, `tests/test_eval_scoring.py`, `tests/test_eval_benchmark.py`) using deterministic mocks without network or API key dependencies.

---

## 5. Milestone & Phase Summary

| Milestone | Scope / Phase | Status | Target / Completed |
|---|---|---|---|
| `v0.1.0` – `v0.3.0` | Core RAG Pipeline, Streamlit UI, FastMCP Server, Google Gemini Migration | Shipped | 2026-10-24 – 2026-10-25 |
| `v0.4.0` | **Phase 1:** Hybrid Search (BM25 + RRF), FlashRank Reranking, Gemini 2.5 Migration | Shipped | 2026-11-30 |
| `v0.5.0` | **Phase 2:** Synthetic QA Dataset Generation (`EVAL-01`, `EVAL-02`) | Complete | 2026-12-07 |
| `v0.5.0` | **Phase 3:** Automated Scoring Suite (`EVAL-03`, `EVAL-04`) | Complete | 2026-12-07 |
| `v0.5.0` | **Phase 4:** Regression Benchmarking (`EVAL-05`, `EVAL-06`) | Complete | 2026-12-08 |
| `v0.6.0` | Cloud Deployment & Containerization (`DEPLOY-01`, `DEPLOY-02`) | Planned | Future |
| `v0.7.0` | Portfolio Demonstration Asset (`PORT-01`, `PORT-02`) | Planned | Future |

For detailed per-version and per-phase change records, see [CHANGELOG.md](CHANGELOG.md).
