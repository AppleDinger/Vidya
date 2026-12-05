---
last_mapped_commit: b2eae65f7ce1cf53700237ab5984dd028091efbd
last_mapped_at: 2026-12-06
---
# Codebase Structure

**Analysis Date:** 2026-12-06

## Directory Layout

```text
Vidya/
├── .planning/                  # GSD project planning, milestones, and codebase docs
│   ├── codebase/               # Generated codebase analysis documents
│   └── milestones/             # Phase plans and summaries (e.g., v0.4-phases/)
├── assets/                     # Representative sample PDFs for manual & empirical testing
├── data/                       # Runtime local data directories (git-ignored contents)
│   ├── chroma_db/              # Persistent ChromaDB SQLite + vector index
│   └── uploads/                # Configured upload directory (created by src/config.py)
├── src/                        # Core Python application package
│   ├── __init__.py             # Package initialization and __version__
│   ├── config.py               # Centralized paths, env loading, model & retrieval defaults
│   ├── ingestion.py            # PDF loading, chunking, embeddings, ChromaDB persistence
│   ├── chain.py                # Hybrid retriever (BM25 + RRF + FlashRank) & LCEL RAG chain
│   └── mcp_server.py           # FastMCP stdio server exposing search & listing tools
├── tests/                      # Verification scripts and live API diagnostics
│   ├── test_sanity.py          # Offline unit & hybrid RRF sanity checks
│   └── check_gemini_quota.py   # Live Gemini model token limit & quota probe CLI
├── app.py                      # Streamlit web UI entrypoint
├── AGENTS.md                   # Repository operating rules and architectural boundaries
├── CHANGELOG.md                # Release history
├── LICENSE.md                  # License text
├── PROGRESS.md                 # Engineering progress notes
├── README.md                   # Architecture overview, quickstart, and deployment guide
├── mcp_config.json.example     # Template MCP client config for Cursor / Claude Desktop
├── requirements.txt            # Python package dependencies
├── .env.example                # Template for required environment variables
└── .gitignore                  # Excludes .env, venv/, __pycache__/, data/chroma_db/, *.pdf
```

Note: `.env` file present - contains environment configuration (git-ignored). `venv/` is present locally as the Python virtual environment (git-ignored).

## Directory Purposes

**`src/`:**
- Purpose: Houses all domain logic, configuration, retrieval pipelines, and external tool interfaces separated from UI presentation.
- Contains: Modular Python files (`__init__.py`, `config.py`, `ingestion.py`, `chain.py`, `mcp_server.py`).
- Key files: `src/config.py`, `src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`

**`tests/`:**
- Purpose: Houses offline verification scripts and live Gemini diagnostic utilities.
- Contains: Standalone executable Python test and diagnostic scripts.
- Key files: `tests/test_sanity.py`, `tests/check_gemini_quota.py`

**`assets/`:**
- Purpose: Stores sample reference documents used to empirically test ingestion, hybrid retrieval, and citations.
- Contains: Multi-page technical PDF(s).
- Key files: `assets/Partially_Hybrid_PQC_Auth.pdf`

**`data/`:**
- Purpose: Runtime storage root created automatically on `src/config.py` import (`src/config.py:14-21`).
- Contains: `data/chroma_db/` (vector index) and `data/uploads/` (directory created by config; `app.py` currently uses OS `tempfile` during upload).
- Key files: Managed dynamically by ChromaDB in `data/chroma_db/` (git-ignored).

**`.planning/`:**
- Purpose: Stores GSD roadmap, requirements, state, milestone archives, and `.planning/codebase/` reference docs.
- Contains: Markdown specs (`PROJECT.md`, `ROADMAP.md`, `REQUIREMENTS.md`, `STATE.md`) and `codebase/` documents.
- Key files: `.planning/PROJECT.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`

## Key File Locations

**Entry Points:**
- `app.py`: Primary Streamlit web application (`streamlit run app.py`)
- `src/mcp_server.py`: FastMCP stdio server (`python src/mcp_server.py` or `mcp dev src/mcp_server.py`)
- `tests/test_sanity.py`: Offline test suite (`python tests/test_sanity.py`)
- `tests/check_gemini_quota.py`: Live Gemini API diagnostic CLI (`python tests/check_gemini_quota.py`)

**Configuration:**
- `src/config.py`: Centralized paths (`BASE_DIR`, `DATA_DIR`, `CHROMA_DIR`, `UPLOADS_DIR`), model lists, legacy aliases, chunking and hybrid retrieval hyperparameters, and `is_api_key_configured()` / `get_active_api_key()`
- `.env.example`: Environment variable template (`GEMINI_API_KEY`, etc.)
- `mcp_config.json.example`: Sample MCP client configuration for Cursor / Claude Desktop
- `requirements.txt`: Python dependency specifications
- `.gitignore`: Secret and generated-artifact exclusions

**Core Logic:**
- `src/ingestion.py`: PDF extraction (`load_pdf`), recursive splitting (`chunk_documents`), resilient Gemini embeddings (`_ResilientGoogleEmbeddings`, `get_embeddings`), ChromaDB CRUD (`create_or_update_vectorstore`, `get_vectorstore`, `get_all_documents_from_vectorstore`, `clear_vectorstore`)
- `src/chain.py`: Grounded prompt templates (`CONTEXTUALIZE_Q_PROMPT`, `QA_PROMPT`), LLM factory (`get_llm`), hybrid RRF + FlashRank retriever (`build_hybrid_retriever`), conversational RAG chain (`build_rag_chain`)

**Testing:**
- `tests/test_sanity.py`: Offline assertions for imports, chunking/metadata, prompt guardrails, MCP server tools, and BM25 + RRF hybrid ranking
- `tests/check_gemini_quota.py`: Online quota, token limit, and `count_tokens` diagnostics

*(Note: `AGENTS.md` and `README.md` reference `python test_sanity.py` at the root, while the actual test file resides at `tests/test_sanity.py`.)*

## Naming Conventions

**Files:**
- Python modules use lowercase `snake_case.py` (`ingestion.py`, `mcp_server.py`, `test_sanity.py`, `check_gemini_quota.py`).
- Documentation and governance files use `UPPERCASE.md` (`AGENTS.md`, `README.md`, `CHANGELOG.md`, `PROGRESS.md`, `LICENSE.md`).
- Example/template configs append `.example` (`.env.example`, `mcp_config.json.example`).

**Directories:**
- Top-level packages and functional directories use lowercase names (`src/`, `tests/`, `assets/`, `data/`).
- Persistent store subdirectories use lowercase `snake_case` (`data/chroma_db/`).

## Where to Add New Code

**New Feature (e.g., RAGAS Evaluation, New Retrieval Strategy, New File Parser):**
- Configuration constants/paths: Add defaults and env lookups in `src/config.py`.
- Document loaders / vector store operations: Add functions in `src/ingestion.py`.
- Retrieval / prompting / evaluation chains: Add builders in `src/chain.py`, or create a dedicated module under `src/` (e.g., `src/evaluation.py`) if introducing a distinct pipeline like RAGAS benchmarking.
- UI controls & inspectors: Wire into `app.py` without placing raw DB or embedding logic in `app.py`.
- Offline tests: Add assertions to `tests/test_sanity.py` or a new `tests/test_*.py` script.

**New Component/Module:**
- Implementation: Place new Python modules inside `src/` (e.g., `src/evaluation.py`, `src/reranker.py`) and keep `src/config.py` as the root dependency.

**New MCP Tool:**
- Implementation: Register `@mcp.tool()` functions in `src/mcp_server.py`, reusing `_ensure_active_api_key()`, `get_vectorstore()` from `src/ingestion.py`, and `build_hybrid_retriever()` from `src/chain.py`.

**Utilities & Diagnostics:**
- Shared runtime helpers: Place in the appropriate `src/` module (`src/config.py` for env/config helpers, `src/ingestion.py` for document/Chroma helpers).
- Standalone diagnostic/benchmark scripts: Place in `tests/` (mirroring `tests/check_gemini_quota.py`).

## Special Directories

**`data/chroma_db/`:**
- Purpose: Local persistent ChromaDB vector collection and SQLite backing files.
- Generated: Yes (created by `src/config.py:20` and populated by `src/ingestion.py`).
- Committed: No (excluded in `.gitignore:20`).

**`data/uploads/`:**
- Purpose: Local upload directory initialized by `src/config.py:21`.
- Generated: Yes (created on `src/config.py` import).
- Committed: No (excluded in `.gitignore:21`).

**`venv/`:**
- Purpose: Local Python virtual environment.
- Generated: Yes (developer-created).
- Committed: No (excluded in `.gitignore:7`).

**`assets/`:**
- Purpose: Holds sample PDF (`assets/Partially_Hybrid_PQC_Auth.pdf`) for reproducible manual and RAGAS evaluation testing.
- Generated: No.
- Committed: Yes (note `.gitignore:22` ignores `*.pdf`, so tracked PDFs require explicit force-add if adding new assets).

**`.planning/`:**
- Purpose: GSD workflow artifacts, milestones, and `.planning/codebase/` architecture maps.
- Generated: Partially (maintained by GSD planning/mapping workflows).
- Committed: Managed by repository workflow.

---

*Structure analysis: 2026-12-06*
