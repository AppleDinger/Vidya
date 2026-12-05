---
last_mapped_commit: b2eae65f7ce1cf53700237ab5984dd028091efbd
last_mapped_at: 2026-12-06
---
# External Integrations

**Analysis Date:** 2026-12-06

## APIs & External Services

**LLM Inference:**
- Google Gemini API (`gemini-2.5-flash`, `gemini-3-flash-preview`, `gemini-flash-latest`) - History-aware query reformulation and zero-temperature (`temperature=0.0`) grounded Q&A synthesis, with automatic fallback across `AVAILABLE_LLM_MODELS` on `429`/`503` quota errors (`src/chain.py`, `src/config.py`, `app.py`)
  - SDK/Client: `langchain-google-genai` (`ChatGoogleGenerativeAI`), `google-genai` (`genai.Client` in `tests/check_gemini_quota.py`)
  - Auth: `GEMINI_API_KEY` (or fallback `GOOGLE_API_KEY`)

**Embeddings:**
- Google Gemini Embedding API (`models/gemini-embedding-001`, `models/gemini-embedding-2`, `models/gemini-embedding-2-preview`) - Document chunk embedding during ingestion (`batch_size=80` with rate-limit backoff and daily-quota model fallback) and resilient query embedding (`_ResilientGoogleEmbeddings` with exponential backoff on `500`/`429`) (`src/ingestion.py`, `src/config.py`)
  - SDK/Client: `langchain-google-genai` (`GoogleGenerativeAIEmbeddings`)
  - Auth: `GEMINI_API_KEY` (or fallback `GOOGLE_API_KEY`)

**Local ML / Reranking:**
- FlashRank (`ms-marco-MiniLM-L-12-v2`) - Second-stage local ONNX cross-encoder reranking of hybrid dense + BM25 candidates down to top-N chunks with `relevance_score` metadata (`src/chain.py`, `src/config.py`)
  - SDK/Client: `flashrank` via `langchain_community.document_compressors.flashrank_rerank.FlashrankRerank` (runs locally on `onnxruntime`; fetches weights on first use if uncached)
  - Auth: None

**Agent Interoperability (MCP):**
- Model Context Protocol Server (`Vidya-Document-Intelligence`) - Exposes `search_documents(query, k=4, use_hybrid=True, use_reranker=True)` and `list_indexed_documents()` over stdio transport to external agents such as Cursor and Claude Desktop (`src/mcp_server.py`, `mcp_config.json.example`)
  - SDK/Client: `mcp[cli]` (`mcp.server.fastmcp.FastMCP` with `mcp.server.mcpserver.MCPServer` compatibility fallback)
  - Auth: `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) validated via `_ensure_active_api_key()`

## Data Storage

**Databases:**
- ChromaDB (local persistent vector database, collection `vidya_collection`) - Stores embedded PDF chunks, document text, lineage metadata (`source`, `file_name`, `page`, `chunk_index`, `total_chunks`), and collection `embedding_model` metadata (`src/ingestion.py`)
  - Connection: Local directory path `CHROMA_DIR` (`data/chroma_db/`, git-ignored) configured in `src/config.py`
  - Client: `langchain-chroma` (`Chroma`) and `chromadb` (`chromadb.PersistentClient`) in `src/ingestion.py`, `src/chain.py`, and `src/mcp_server.py`

**File Storage:**
- Local filesystem only - Data directories `DATA_DIR` (`data/`), `CHROMA_DIR` (`data/chroma_db/`), and `UPLOADS_DIR` (`data/uploads/`) are created in `src/config.py`. Uploaded PDFs in `app.py` are written to temporary files via `tempfile.NamedTemporaryFile` for `PyPDFLoader` parsing and deleted immediately after loading. Sample verification corpus resides in `assets/Partially_Hybrid_PQC_Auth.pdf`.

**Caching:**
- In-memory session state only - `st.session_state` in `app.py` caches `vectorstore`, `rag_chain`, `chain_config`, `indexed_docs_info`, `chat_history`, and `messages` for the active Streamlit session. No external cache (e.g., Redis) is used.

## Authentication & Identity

**Auth Provider:**
- None (no end-user authentication; API-key-based access to Google Gemini endpoints)
  - Implementation: `get_active_api_key()` and `is_api_key_configured()` in `src/config.py` check `GEMINI_API_KEY` / `GOOGLE_API_KEY` and reject placeholder values starting with `"your_"`. `app.py` provides an in-memory password input fallback when no `.env` key is configured; `src/mcp_server.py` raises `ValueError` if unconfigured.

## Monitoring & Observability

**Error Tracking:**
- None (no external error tracking service such as Sentry or Datadog)

**Logs:**
- UI banners (`st.error`, `st.warning`, `st.info` in `app.py`), returned error strings from MCP tools (`src/mcp_server.py`), and stdout diagnostics (`tests/check_gemini_quota.py`, `tests/test_sanity.py`). Standard Python `logging` is not configured.

## CI/CD & Deployment

**Hosting:**
- Local execution (`streamlit run app.py`, `python src/mcp_server.py`) and Streamlit Community Cloud (`README.md`)

**CI Pipeline:**
- None detected (no `.github/workflows/` or CI pipeline configuration files present)

## Environment Configuration

**Required env vars:**
- `GEMINI_API_KEY` (primary) or `GOOGLE_API_KEY` (fallback) - Required for all Gemini LLM and embedding calls (`src/config.py`, `app.py`, `src/mcp_server.py`, `tests/check_gemini_quota.py`)
- `GEMINI_MODEL_NAME` (optional, default `gemini-2.5-flash`) - Configures default LLM model (`src/config.py`)
- `GEMINI_EMBEDDING_MODEL` (optional, default `models/gemini-embedding-001`) - Configures default embedding model (`src/config.py`)

**Secrets location:**
- Local `.env` file in project root (`.env` and `.env.example` files present; `.env` is excluded by `.gitignore`; contents not inspected)
- Streamlit Community Cloud dashboard Secrets / `.streamlit/secrets.toml` (per `README.md` and `.gitignore`)
- External MCP host configuration (`env` block in `mcp_config.json.example`)

## Webhooks & Callbacks

**Incoming:**
- None

**Outgoing:**
- None

---

*Integration audit: 2026-12-06*
