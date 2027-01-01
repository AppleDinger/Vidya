# Software Requirements Specification (SRS) — Vidya

**Project:** Vidya (विद्या) — Document Intelligence & Conversational RAG Platform  
**Version Baseline:** `v1.0.0` (Phases 1–8 Complete; Live Cloud App, Portfolio Showcase & Production Release Verified)  
**Target Audience:** Technical Recruiters, AI Engineering Teams, External LLM Agents (Cursor / Claude Desktop)  
**Last Synced:** 2027-01-02 (Phase 8 / `v1.0.0` Release: Live Showcase URL, Demo GIF, PDF Hygiene, Auto-Dismissing Toasts & Hot-Reload Guard)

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
| `app.py` | Editorial Precision NotebookLM 3-pane Streamlit UI (`.streamlit/config.toml` Light Mode Default), homepage with hidden sidebar, Auth (`EmailNotFoundError` → `"Sign Up Instead →"`) / Guest Demo gate, draft chat on sign-in, sticky workspace topbar, sidebar multi-chat CRUD, collapsible right `Sources` + `Library` panel (`<= 5` PDFs/chat, immediate uploader clear, background upload progress bar), auto-dismissing `st.toast` background upload notifications (Light/Dark Mode legible), `Account & Settings`, RAGAS KPI strip, paired parameter controls, sanitized `_serialize_citations`, HTML-escaped `render_source_chunks` inspector, and greyed-out `[data-test-script-state="running"]` overlay. |
| `src/config.py` | Centralized hyperparameters, directory paths (`CHROMA_DIR`, `EVAL_DATASETS_DIR`, `EVAL_RESULTS_DIR`, `EVAL_CHROMA_DIR`, `SUMMARIES_DIR`), model defaults & `normalize_embedding_model()` aliases, byte-exact quotas (`20 MB` / `20` PDFs user, `5 MB` / `1` temp PDF guest, `5` PDFs/chat), guarded `os.getenv` -> `st.secrets` configuration bridge (`_get_streamlit_secret`, `get_config_value`), and backend gates (`is_api_key_configured`, `is_supabase_configured`, `is_pgvector_configured`, `get_active_vector_backend`, `is_jwt_configured`, plus unused optional `is_qdrant_configured` gate). |
| `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `packages.txt`, `.streamlit/config.toml`, `.streamlit/secrets.toml.example` | Production container packaging (`python:3.13-slim`, non-root `vidya` user, pre-cached FlashRank weights, `/_stcore/health`, plus unused optional `--profile local-qdrant` service) and Streamlit Community Cloud build/server/secrets configuration (`libgomp1`, `headless`, `enableXsrfProtection`, `maxUploadSize=20`). |
| `src/auth.py` | Argon2id password hashing (`argon2-cffi`), `HS256` JWT issuance/verification (`PyJWT`), `HttpOnly` cookie header builders/reader, `EmailNotFoundError`, `change_user_password`, `delete_user_account`, and Guest/Demo session & temp-only logout cleanup. |
| `src/storage.py` | `StorageRepository` (Supabase Postgres + private `vidya-pdfs` Storage, `_normalize_supabase_url`) and `InMemoryStorageRepository` with SHA-256 deduplication, byte-exact quotas (`20 MB / 20 PDFs`), `_sanitize_message_payload()` NUL/surrogate/float hygiene across chats/documents/messages, `delete_user_document`, `update_user_password`, `delete_user`, and multi-chat relational CRUD. |
| `supabase/schema.sql` | PostgreSQL DDL for `users`, `chats`, `documents`, `chat_documents`, `messages` (JSONB `citations_json`, `graph_payload`), and `document_chunks` (`pgvector` `halfvec(3072)` HNSW index + `match_document_chunks` RPC), RLS locks, and `service_role` grants. |
| `src/ingestion.py` | PDF loading (`PyPDFLoader` with 1-indexed page normalization), `sanitize_text`/`sanitize_json_value`/`sanitize_metadata`/`_sanitize_documents`/`_prepare_scoped_chunks` (PostgreSQL `22P05` `\u0000` & lone-surrogate prevention), semantic chunking (`RecursiveCharacterTextSplitter`), `generate_broad_summary_file()`, `extract_text_content()`, `BackgroundUploadManager`, `_ResilientGoogleEmbeddings`, Supabase `pgvector` batched/cancellable upserts (plus retained legacy Qdrant helpers), and ChromaDB helpers for `src/mcp_server.py` & `src/eval_scoring.py`. |
| `src/chain.py` | History-aware query reformulation, `build_scoped_pgvector_retriever` (mandatory `(user_id, document_id)` scoping + BM25 + `_ResilientRerankRetriever` with Hybrid RRF fallback + `_SummaryAwareRetriever` + deterministic `chunk_index` tie-breaking), ChromaDB `build_hybrid_retriever` (MCP/eval/local), retained optional Qdrant retriever (`build_scoped_qdrant_retriever`), and deterministic `temperature=0.0` citation prompting. |
| `src/mcp_server.py` | Stdio Model Context Protocol server (`FastMCP` / `MCPServer`) exposing `search_documents` and `list_indexed_documents`. |
| `src/eval_dataset.py` | Deterministic, lineage-preserving synthetic QA dataset generator (`QASampleRecord`, `load_qa_dataset`, `to_ragas_records`, `_atomic_write_text`) and CLI. |
| `src/eval_scoring.py` | Automated 3-mode RAGAS evaluation suite (`ragas.evaluate()`), isolated eval ChromaDB manager (`ensure_eval_vectorstore`), multi-level aggregations, Free Tier resilience, and atomic JSON/Markdown reporting. |
| `src/eval_benchmark.py` | Regression benchmark harness (`BenchmarkReport`, `evaluate_benchmark`, `render_benchmark_markdown`) enforcing calibrated per-mode floors, relative-drop delta, and `min_valid_ratio` gating with optional `--live` delegation and CI exit codes. |

### 2.2 Default Technology Stack
- **Runtime:** Python 3.10+ (`3.13` in Docker & GitHub Actions CI)
- **Frontend:** Streamlit
- **Database & Vector Store:** Supabase Postgres + Private Storage (`vidya-pdfs`) + `pgvector` (`halfvec(3072)` HNSW) for cloud multi-tenant RAG; local ChromaDB (`langchain-chroma`) for `src/mcp_server.py` and `src/eval_scoring.py` (`qdrant-client` / `langchain-qdrant` retained in codebase as unused optional legacy adapter)
- **Orchestration & Retrieval:** LangChain (`1.x` / `langchain_classic` compat), `rank_bm25`, `flashrank` (`ms-marco-MiniLM-L-12-v2`)
- **LLM & Embeddings:** Google Gemini (`gemini-2.5-flash` default; `gemini-3-flash-preview`, `gemini-flash-latest` selectable) and `models/gemini-embedding-001` default (`models/gemini-embedding-2`, `models/gemini-embedding-2-preview` selectable) via `langchain-google-genai`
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
- **FR-07 (Editorial Precision Streamlit Workbench & Source Inspector):** `app.py` (with `.streamlit/config.toml`) provides the Editorial Precision UI (`48px` utility bar, `11px` reproducibility footer, Vernier scrollbar), instant pre-computed PQC baseline hydration with 1-click presets, RAGAS KPI strip with `[?]` popovers and JSON/CSV/URL export, paired `slider` + monospace `number_input` parameter controls with `[Reset to Default]`, two-step destructive reset with Empty State recovery, skeleton loaders, credential-redacted actionable errors, keyboard shortcuts, and HTML-escaped collapsible `[Page X]` + `Rerank Score` source chunk cards.
- **FR-08 (Model Context Protocol Server):** `src/mcp_server.py` exposes `search_documents(query, k=4, use_hybrid=True, use_reranker=True)` and `list_indexed_documents` over stdio, compatible with Cursor and Claude Desktop (`mcp_config.json.example`).

### 3.4 Automated RAGAS Evaluation Pipeline (`v0.5.0` — Implemented)
- **FR-09 (`EVAL-01`, `EVAL-02` — Synthetic QA Dataset Generation, Implemented):** `src/eval_dataset.py` deterministically samples page-stratified and proximate multi-context chunks (excluding low-signal/bibliography blocks), synthesizes structured QA pairs (`single_hop_factual`, `multi_context_reasoning`, `technical_definition`) at `temperature=0.0`, and atomically persists UTF-8 JSONL + `.meta.json` manifests with `to_ragas_records()` projection.
- **FR-10 (`EVAL-03`, `EVAL-04` — Automated Scoring Suite, Implemented):** `src/eval_scoring.py` evaluates single-turn RAG responses across `dense_only`, `hybrid_rrf`, and `hybrid_reranked` modes using an isolated `data/eval_chroma_db/` index (`.eval_index_meta.json` reuse guard) and RAGAS 0.4.4 (`Faithfulness`, `AnswerRelevancy(strictness=1)`, `ContextRecall`, `ContextPrecision`), computing per-mode stats, deltas vs. `dense_only`, per-`question_type` breakdowns, and lowest-scoring diagnostics persisted atomically as secret-free JSON (`allow_nan=False`) and Markdown.
- **FR-11 (`EVAL-05`, `EVAL-06` — CI Regression Benchmarking, Implemented):** `src/eval_benchmark.py` enforces calibrated per-mode `DEFAULT_EVAL_THRESHOLDS`, relative-drop regression delta (`DEFAULT_EVAL_MAX_REGRESSION_DELTA = 0.05`), and metric validity ratio (`DEFAULT_EVAL_MIN_VALID_RATIO = 0.75`) against Phase 3 baseline reports (or `--live` `run_evaluation()` runs), persisting atomic JSON/Markdown benchmark reports and integrating with `.github/workflows/eval_ci.yml` for deterministic `push`/`pull_request` offline CI and secret-guarded `workflow_dispatch` live runs.

### 3.5 Multi-Chat, Auth & Cloud Storage (`v0.6.0` — Implemented, Phase 6)
- **FR-12 (`AUTH-01`, `AUTH-02` — Custom Auth & Guest Demo Access, Implemented):** `src/auth.py` implements Argon2id password hashing + `HS256` JWTs + `HttpOnly` cookie session handling backed by Supabase Postgres, plus a one-click pre-seeded Guest/Demo account (`5 MB / 1 temp PDF` quota purged on logout) for instant portfolio visitor evaluation.
- **FR-13 (`STOR-01`, `STOR-02` — Supabase Storage & Postgres Persistence, Implemented):** `supabase/schema.sql` and `src/storage.py` manage private Supabase Storage PDFs (`{user_id}/{file_hash}.pdf`) with SHA-256 deduplication and byte-exact `20 MB / 20 PDFs` user limits (`5 MB / 1 temp PDF` guest), plus relational Postgres CRUD for `users`, `chats`, `documents`, `messages` (`citations_json`, `graph_payload`), and `chat_documents` with NUL-byte/surrogate sanitization.
- **FR-14 (`CHAT-01`, `CHAT-02`, `VEC-01`, `VEC-02` — Multi-Chat & Scoped `pgvector` Retrieval, Implemented):** `app.py` provides sidebar multi-chat CRUD (`create`, `switch`, `rename`, `delete`) and cross-chat `Sources` attachment (`<= 5` PDFs/chat); `src/ingestion.py` and `src/chain.py` index `document_chunks` in Supabase `pgvector` (`halfvec(3072)` HNSW) and enforce mandatory `(user_id, document_id)` scoping on both dense (`match_document_chunks` RPC) and BM25 scroll paths with empty-doc short-circuiting and deterministic `chunk_index` tie-breaking (optional legacy Qdrant functions remain in codebase unused in production).

### 3.6 Deployment & Portfolio Assets (`v0.7.0`–`v1.0.0`)
- **FR-15 (`DEPLOY-01`, `DEPLOY-02` — Deployment & Production Infra, `v0.7.0`, Phase 7 — Implemented & Live Verified):**
  - Live Streamlit Community Cloud deployment (`share.streamlit.io`) using **Supabase `pgvector`** (`halfvec(3072)` HNSW + `match_document_chunks` RPC), guarded `os.getenv` -> `st.secrets` bridge (`src/config.py`, `src/auth.py`, `src/storage.py`, `src/ingestion.py`), `packages.txt`, `.streamlit/config.toml` `[server]`, `.streamlit/secrets.toml.example`, `BackgroundUploadManager`, and resilient FlashRank fallback.
  - Production-ready hardened `Dockerfile` (`python:3.13-slim`, non-root `vidya` user, pre-cached FlashRank `ms-marco-MiniLM-L-12-v2`, `:8501`, `/_stcore/health`), `.dockerignore`, and `docker-compose.yml` (`vidya` + optional `--profile local-qdrant` `qdrant/qdrant:v1.15.1` service).
- **FR-16 (`PORT-01`, `PORT-02` — Portfolio Demonstration Asset, `v1.0.0`, Phase 8 — Implemented & Complete):**
  - Embedded `assets/demo.gif` (`720×309`, 423 frames) walkthrough above the fold in `README.md` demonstrating multi-chat background ingestion, `[Page X]` citations, and chunk auditing.
  - Restructured `README.md` into a clean, de-emojified recruiter-first showcase featuring the live Streamlit Community Cloud URL (`https://vidyabyapd.streamlit.app/`), empirical RAGAS benchmarks, architecture diagram, and engineering trade-offs above setup and extracted deployment/MCP guides (`dev/deployment.md`, `dev/mcp.md`), verified offline by `tests/test_deploy_infra.py`.

---

## 4. Non-Functional Requirements & Constraints

- **NFR-01 (Zero Hallucination):** `temperature` must remain `0.0`; answers must cite `[Page X]` or decline when context is insufficient. Non-deterministic generation (`temperature > 0`) is out of scope.
- **NFR-02 (Secrets & Data Hygiene):** `.env`, API keys (`AIza...`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`), `data/chroma_db/`, and `data/eval_chroma_db/` must never be committed to git. All GenAI/RAGAS entry points must gate on `is_api_key_configured()` before external calls, and persisted diagnostic errors must redact credential patterns.
- **NFR-03 (Free Tier Resilience):** Ingestion and evaluation pipelines must pace requests, apply bounded exponential backoff on transient `429`/`500`/`503`/`RESOURCE_EXHAUSTED` errors, and rotate across `AVAILABLE_LLM_MODELS` on `PerDay`/`RequestsPerDay` quota exhaustion.
- **NFR-04 (Atomic & Strict Persistence):** Evaluation datasets and reports must be written atomically (`NamedTemporaryFile` + `os.fsync` + `os.replace`) with UTF-8 encoding and `allow_nan=False`.
- **NFR-05 (Offline Testability):** Core modules, auth/storage isolation, `pgvector` (plus retained Qdrant) multi-chat scoping, deployment packaging, and UI must be verifiable via fast offline test suites (`tests/test_sanity.py`, `tests/test_eval_dataset.py`, `tests/test_eval_scoring.py`, `tests/test_eval_benchmark.py`, `tests/test_auth_storage.py`, `tests/test_qdrant_multichat.py`, `tests/test_pgvector_multichat.py`, `tests/test_ui_app.py`, `tests/test_deploy_infra.py`) using deterministic mocks and `AppTest` without network or API key dependencies.

---

## 5. Milestone & Phase Summary

| Milestone | Scope / Phase | Status | Target / Completed |
|---|---|---|---|
| `v0.1.0` – `v0.3.0` | Core RAG Pipeline, Streamlit UI, FastMCP Server, Google Gemini Migration | Shipped | 2026-10-24 – 2026-10-25 |
| `v0.4.0` (Phase 1) | Hybrid Search (BM25 + RRF), FlashRank Reranking, Gemini 2.5 Migration | Shipped | 2026-11-30 |
| `v0.5.0` (Phase 2) | Synthetic QA Dataset Generation (`EVAL-01`, `EVAL-02`) | Complete | 2026-12-07 |
| `v0.5.0` (Phase 3) | Automated Scoring Suite (`EVAL-03`, `EVAL-04`) | Complete | 2026-12-07 |
| `v0.5.0` (Phase 4) | Regression Benchmarking (`EVAL-05`, `EVAL-06`) | Complete | 2026-12-08 |
| `v0.5.0` (Phase 5) | UI and UX Overhaul (`UI-01`–`UI-07`, Editorial Precision & Landing Page) | Complete | 2026-12-25 |
| `v0.6.0` (Phase 6) | Multi-Chat, Auth & Supabase Storage (`AUTH-01`–`VEC-02`) | Shipped / Complete | 2026-12-12 |
| `v0.7.0` (Phase 7) | Deployment & Production Infra (`DEPLOY-01`, `DEPLOY-02`, Supabase `pgvector`) | Complete (Live Verified) | 2026-12-30 |
| `v1.0.0` (Phase 8) | Portfolio Demonstration Asset (`PORT-01`, `PORT-02`, `assets/demo.gif`, `https://vidyabyapd.streamlit.app/`, Recruiter-First `README.md`) & Production Release | Complete | 2027-01-02 |

For detailed per-version and per-phase change records, see [CHANGELOG.md](CHANGELOG.md).
