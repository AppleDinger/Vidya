---
last_mapped_commit: b2eae65f7ce1cf53700237ab5984dd028091efbd
last_mapped_at: 2026-12-06
---
# Technology Stack

**Analysis Date:** 2026-12-06

## Languages

**Primary:**
- Python 3.10+ (environment running Python 3.13.15) - Used across all application, ingestion, retrieval, MCP server, and test modules (`app.py`, `src/config.py`, `src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`, `tests/test_sanity.py`, `tests/check_gemini_quota.py`)

**Secondary:**
- HTML/CSS - Inline custom styling embedded via `st.markdown(..., unsafe_allow_html=True)` in `app.py`
- JSON - MCP client configuration template (`mcp_config.json.example`) and GSD config (`.planning/config.json`)
- Markdown - Project documentation and engineering governance (`README.md`, `AGENTS.md`, `CHANGELOG.md`, `PROGRESS.md`)

## Runtime

**Environment:**
- Python 3.13.15 in `./venv` (supports Python 3.10–3.13 per `AGENTS.md` and `README.md`)

**Package Manager:**
- `pip` 26.2.1 with `requirements.txt`
- Lockfile: Missing (only `requirements.txt` with `>=` minimum version constraints; no `requirements.lock`, `poetry.lock`, or `uv.lock`)

## Frameworks

**Core:**
- `streamlit>=1.35.0` (installed `1.66.1`) - Reactive web UI, sidebar hyperparameter controls, session state chat history, and collapsible source chunk inspector (`app.py`)
- `langchain>=0.3.0` (installed `1.4.7`, with `langchain-classic` `1.0.8` fallback) - LCEL conversational retrieval orchestration (`create_history_aware_retriever`, `create_retrieval_chain`, `create_stuff_documents_chain`, `EnsembleRetriever`, `ContextualCompressionRetriever`) (`src/chain.py`)
- `langchain-core` (installed `1.7.0`) - Core abstractions (`Document`, `BaseRetriever`, `ChatPromptTemplate`, `MessagesPlaceholder`, `HumanMessage`, `AIMessage`) (`src/ingestion.py`, `src/chain.py`, `app.py`)
- `langchain-community>=0.3.0` (installed `0.4.2`) - Document loaders (`PyPDFLoader`), sparse retrieval (`BM25Retriever`), and reranking (`FlashrankRerank`) (`src/ingestion.py`, `src/chain.py`)
- `mcp[cli]` (installed `mcp` `2.3.0`) - Model Context Protocol server (`FastMCP` / `MCPServer`) exposing `search_documents` and `list_indexed_documents` tools over stdio (`src/mcp_server.py`)

**Testing:**
- Custom Python assertion script (`tests/test_sanity.py`) - Offline unit and integration sanity checks executed directly via `python tests/test_sanity.py` (no `pytest` or `unittest` runner configured)
- Live Gemini API diagnostic script (`tests/check_gemini_quota.py`) - Model token limit inspection, live quota probing, and token counting via `google-genai`

**Build/Dev:**
- `mcp[cli]` (`mcp dev src/mcp_server.py`) - FastMCP inspector and development CLI (`AGENTS.md`, `README.md`)
- Standard Python `venv` (`./venv`) - Isolated local virtual environment (`AGENTS.md`)

## Key Dependencies

**Critical:**
- `langchain-google-genai>=2.0.0` (installed `4.4.2`) - Provides `ChatGoogleGenerativeAI` and `GoogleGenerativeAIEmbeddings` for Gemini LLM synthesis and vector embeddings (`src/chain.py`, `src/ingestion.py`)
- `langchain-chroma>=0.1.4` (installed `1.1.0`) & `chromadb>=0.5.0` (installed `1.5.9`) - Local persistent vector database (`Chroma`, `chromadb.PersistentClient`) storing document chunks and lineage metadata (`src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`)
- `pypdf>=4.2.0` (installed `6.21.2`) - PDF parsing and per-page text extraction backing `PyPDFLoader` (`src/ingestion.py`)
- `rank_bm25>=0.2.2` (installed `0.2.2`) - Sparse lexical BM25 keyword retrieval backing `BM25Retriever` for hybrid Reciprocal Rank Fusion (`src/chain.py`)
- `flashrank>=0.2.9` (installed `FlashRank` `0.2.10`, backed by `onnxruntime` `1.31.0`) - Local ONNX cross-encoder reranker (`ms-marco-MiniLM-L-12-v2`) used by `FlashrankRerank` (`src/chain.py`, `src/config.py`)

**Infrastructure:**
- `python-dotenv>=1.0.1` (installed `1.2.4`) - Loads environment variables from `.env` at startup (`src/config.py`)
- `langchain-text-splitters` (installed `1.1.3`) - Provides `RecursiveCharacterTextSplitter` for semantic chunking (`src/ingestion.py`)
- `google-genai` (installed `2.33.0`, transitive via `langchain-google-genai`) - Direct `genai.Client` API probing in `tests/check_gemini_quota.py`

## Configuration

**Environment:**
- Environment variables loaded from `.env` in the repository root via `load_dotenv(dotenv_path=BASE_DIR / ".env")` in `src/config.py` (`.env` and `.env.example` exist in the repository root; contents are excluded from inspection)
- Centralized settings in `src/config.py`:
  - `GEMINI_API_KEY` (primary) / `GOOGLE_API_KEY` (fallback) resolved via `get_active_api_key()` and validated via `is_api_key_configured()`
  - `GEMINI_MODEL_NAME` (defaults to `gemini-2.5-flash`; legacy aliases map deprecated Gemini 1.5/2.0/2.5-pro names; UI selector offers `gemini-2.5-flash`, `gemini-3-flash-preview`, `gemini-flash-latest`)
  - `GEMINI_EMBEDDING_MODEL` (defaults to `models/gemini-embedding-001`; legacy aliases map `text-embedding-004`; fallback models include `models/gemini-embedding-2` and `models/gemini-embedding-2-preview`)
  - `DEFAULT_TEMPERATURE = 0.0`, `DEFAULT_CHUNK_SIZE = 1000`, `DEFAULT_CHUNK_OVERLAP = 200`, `DEFAULT_RETRIEVAL_K = 4`, `DEFAULT_HYBRID_CANDIDATES_K = 10`, `DEFAULT_DENSE_WEIGHT = 0.5`, `DEFAULT_SPARSE_WEIGHT = 0.5`, `DEFAULT_RERANKER_MODEL = "ms-marco-MiniLM-L-12-v2"`
- `mcp_config.json.example` provides client launch configuration for external MCP hosts (Cursor, Claude Desktop)

**Build:**
- `requirements.txt` defines Python package dependencies; no `pyproject.toml`, `setup.py`, `Dockerfile`, or frontend bundler configs exist

## Platform Requirements

**Development:**
- Python 3.10–3.13 with `./venv` virtual environment
- Outbound HTTPS connectivity to Google Gemini API endpoints (and initial model download for FlashRank ONNX weights)
- Local disk write access for `data/chroma_db/` and `data/uploads/` (`src/config.py`); Windows SQLite file-lock fallback handling is implemented in `src/ingestion.py` (`_clear_collection_entries`, `clear_vectorstore`)

**Production:**
- Streamlit web runtime (`streamlit run app.py`), targeting Streamlit Community Cloud (`README.md`)
- Standalone stdio MCP server runtime (`python src/mcp_server.py` or `mcp dev src/mcp_server.py`) for IDE/agent integrations

---

*Stack analysis: 2026-12-06*
