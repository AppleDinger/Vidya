# Changelog

All notable changes to **Vidya** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [0.4.0] — 2026-11-30

### Added
- **Hybrid Lexical + Semantic Retrieval (`src/chain.py`)**: Implemented `build_hybrid_retriever()` combining dense `ChromaDB` vector similarity with sparse `BM25Retriever` (`rank_bm25`) using **Reciprocal Rank Fusion (RRF)** via `EnsembleRetriever`.
- **FlashRank Cross-Encoder Reranking (`src/chain.py`)**: Added second-stage reranking via `ContextualCompressionRetriever` + `FlashrankRerank` (`ms-marco-MiniLM-L-12-v2`) to refine fused candidates down to Top-N chunks with `relevance_score` metadata.
- **Persistent Corpus Reconstruction (`src/ingestion.py`)**: Added `get_all_documents_from_vectorstore()` to rebuild BM25 indices directly from persisted ChromaDB chunks across sessions and inside the MCP server without re-uploading PDFs.
- **Rate-Limit & Transient Error Resilience (`src/ingestion.py`)**:
  - Batched `create_or_update_vectorstore()` (`batch_size=80`) with automatic `429 RESOURCE_EXHAUSTED` backoff so multi-page PDFs (>100 chunks) ingest reliably under Gemini API Free Tier RPM limits.
  - Added `_ResilientGoogleEmbeddings` with exponential backoff and fresh client retry for transient `500 INTERNAL` / `429` `embed_query` errors.
- **Hybrid Controls & Score Inspector (`app.py`)**: Added sidebar toggles for Hybrid Search (BM25 + RRF) and FlashRank Reranker, a Dense vs. Sparse RRF weight slider, extracted `render_source_chunks()`, and surfaced `Rerank Score` badges in the collapsible source inspector.
- **Hybrid Unit Tests (`test_sanity.py`)**: Added `test_hybrid_retriever_rrf()` verifying BM25 + RRF exact technical term ranking offline.
- **Sample Verification Corpus (`assets/Partially_Hybrid_PQC_Auth.pdf`)**: Empirically verified 20-page (165-chunk) ingestion, `[Page X]` citations, multi-turn history reformulation, zero-hallucination fallback, and live MCP tool responses.

### Changed
- **Model & Embedding Migration (`src/config.py`, `app.py`, `.env.example`)**:
  - Updated default LLM from `gemini-1.5-pro` to `gemini-2.5-flash` (with `gemini-2.5-flash`, `gemini-3.1-pro-preview`, and `gemini-2.5-flash-lite` in the UI selector).
  - Updated default embedding model from `models/text-embedding-004` to `models/gemini-embedding-001`.
  - Added `_LEGACY_LLM_ALIASES` and `_LEGACY_EMBEDDING_ALIASES` in `src/config.py` to automatically upgrade deprecated `.env` model entries.
- **MCP Server Upgrade (`src/mcp_server.py`)**: Updated `search_documents(query, k=4, use_hybrid=True, use_reranker=True)` to use `build_hybrid_retriever()` and display `Rerank Score` (handling `numpy.float32` via `float()`).
- **Dependencies (`requirements.txt`)**: Added `rank_bm25>=0.2.2` and `flashrank>=0.2.9`.
- **Documentation Sync (`README.md`, `AGENTS.md`, `PROGRESS.md`)**: Replaced remaining OpenAI references with Google Gemini 2.5 + `models/gemini-embedding-001`, updated the Mermaid architecture diagram for Hybrid RAG, documented FastMCP integration, and marked `v0.3.0` In Progress and `v0.4.0` Phase 1 tasks as complete.

---

## [0.3.0] — 2026-10-25 (Commit `d53aee4`)

### Added
- **Google Gemini Stack (`src/config.py`, `src/ingestion.py`, `src/chain.py`, `requirements.txt`)**: Integrated `langchain-google-genai` with dual support for `GEMINI_API_KEY` and `GOOGLE_API_KEY`, plus `is_api_key_configured()` and `get_active_api_key()` helpers.
- **Dynamic Model Selector (`app.py`)**: Added sidebar model switching (`gemini-1.5-pro`, `gemini-1.5-flash`, `gemini-2.0-flash`) and system diagnostics telemetry.
- **Cross-Version Compatibility (`src/mcp_server.py`, `src/chain.py`)**:
  - Added `FastMCP` / `MCPServer` import fallback in `src/mcp_server.py` supporting both `mcp` 1.x and 2.x.
  - Added `langchain.chains` / `langchain_classic.chains` import fallback in `src/chain.py`.
- **Agentic Workflow Infrastructure (`.agents/`)**: Added GSD agent definitions (`gsd-planner`, `gsd-executor`, `gsd-verifier`, `gsd-debugger`, `gsd-researcher`) and skill playbooks.

### Changed
- **Migrated from OpenAI to Google Gemini**: Replaced `ChatOpenAI` / `OpenAIEmbeddings` with `ChatGoogleGenerativeAI` and `GoogleGenerativeAIEmbeddings`.
- **Updated Templates & Docs**: Updated `.env.example`, `mcp_config.json.example`, `AGENTS.md`, `PROGRESS.md`, `README.md`, and `test_sanity.py` for Gemini configuration.

---

## [0.2.0] — 2026-10-24 (Commit `db7647b`, `81291dd`)

### Added
- **Model Context Protocol Server (`src/mcp_server.py`)**: Exposed Vidya's persistent ChromaDB knowledge base via `FastMCP` (`Vidya-Document-Intelligence`) with `search_documents` and `list_indexed_documents` tools over stdio.
- **MCP Client Template (`mcp_config.json.example`)**: Added ready-to-use JSON configuration for Cursor and Claude Desktop.
- **Engineering Governance (`AGENTS.md`, `PROGRESS.md`, `LICENSE.md`)**: Added architectural boundary rules, roadmap tracking, and GNU AGPL v3 license (`81291dd`).
- **MCP Verification (`test_sanity.py`)**: Added `test_mcp_server()` to validate server initialization and empty-store handling.
- **Dependencies (`requirements.txt`)**: Added `mcp[cli]`.

---

## [0.1.0] — 2026-10-24 (Commit `e23191d`)

### Added
- **Initial RAG Platform Scaffolding**: Created `src/config.py`, `src/ingestion.py`, `src/chain.py`, `app.py`, `requirements.txt`, `.env.example`, `.gitignore`, and `README.md`.
- **PDF Ingestion & Chunking (`src/ingestion.py`)**: Implemented `PyPDFLoader` with 1-indexed page normalization and `RecursiveCharacterTextSplitter` (`chunk_size=1000`, `chunk_overlap=200`) persisted to `ChromaDB`.
- **Grounded Conversational Chain (`src/chain.py`)**: Implemented history-aware query reformulation (`create_history_aware_retriever`), deterministic prompting (`temperature=0.0`), `[Page X]` citation rules, and explicit fallback when context is absent.
- **Streamlit UI (`app.py`)**: Built chat interface with PDF upload, hyperparameter sliders, and collapsible chunk inspectability expanders.
- **Sanity Suite (`test_sanity.py`)**: Added initial offline tests for imports, chunking metadata, and prompt guardrails.
