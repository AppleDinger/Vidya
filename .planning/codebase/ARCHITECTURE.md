---
last_mapped_commit: b2eae65f7ce1cf53700237ab5984dd028091efbd
last_mapped_at: 2026-12-06
---
<!-- refreshed: 2026-12-06 -->
# Architecture

**Analysis Date:** 2026-12-06

## System Overview

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                        Presentation & Agent Interfaces                   │
├────────────────────────────────────┬────────────────────────────────────┤
│         Streamlit Web UI           │          FastMCP Server            │
│             `app.py`               │        `src/mcp_server.py`         │
└─────────────────┬──────────────────┴─────────────────┬──────────────────┘
                  │                                    │
                  ▼                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    Reasoning & Hybrid Retrieval Layer                    │
│                             `src/chain.py`                              │
│  History-Aware Reformulation · Dense + BM25 RRF · FlashRank Reranking   │
└─────────────────┬────────────────────────────────────┬──────────────────┘
                  │                                    │
                  ▼                                    ▼
┌────────────────────────────────────┐ ┌──────────────────────────────────┐
│   Ingestion & Persistence Layer    │ │      Configuration Layer         │
│         `src/ingestion.py`         │ │         `src/config.py`          │
│  PyPDFLoader · Splitter · Chroma   │ │  Paths · Models · Defaults · Key │
└─────────────────┬──────────────────┘ └──────────────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                       Storage & External Services                        │
├────────────────────────────────────┬────────────────────────────────────┤
│     Persistent Vector Store        │      Google Gemini GenAI API       │
│         `data/chroma_db/`          │   LLM & Embedding Endpoints        │
└────────────────────────────────────┴────────────────────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| Streamlit UI | Session state, sidebar controls, PDF upload orchestration, chat rendering, chunk inspection | `app.py` |
| MCP Server | Exposes `search_documents` and `list_indexed_documents` tools over stdio via FastMCP | `src/mcp_server.py` |
| Reasoning & Retrieval | Prompt templates, deterministic LLM setup, hybrid BM25 + dense RRF retriever, FlashRank reranker, LCEL RAG chain | `src/chain.py` |
| Ingestion & Vector Store | PDF loading, 1-indexed page normalization, recursive chunking, resilient Gemini embeddings, ChromaDB persistence/reset | `src/ingestion.py` |
| Configuration | Single source of truth for filesystem paths, `.env` loading, legacy model aliases, retrieval/chunking defaults, API key lookup | `src/config.py` |
| Package Metadata | Package version declaration (`__version__ = "1.0.0"`) | `src/__init__.py` |

## Pattern Overview

**Overall:** Layered Modular RAG Architecture with Dual Interfaces (Web UI + MCP Stdio Server)

**Key Characteristics:**
- **Strict Layer Separation:** Presentation (`app.py`) and agent interoperability (`src/mcp_server.py`) never implement raw chunking math or ChromaDB internals directly; both delegate to `src/ingestion.py` and `src/chain.py`.
- **Two-Stage Hybrid Retrieval:** Combines dense semantic vector search (`Chroma`) and in-memory sparse lexical search (`BM25Retriever` reconstructed from ChromaDB documents) via Reciprocal Rank Fusion (`EnsembleRetriever`), followed by local ONNX cross-encoder reranking (`FlashrankRerank` wrapped in `ContextualCompressionRetriever`).
- **Zero-Hallucination Grounding:** Enforces `DEFAULT_TEMPERATURE = 0.0` (`src/config.py:60`), negative-constraint system prompting (`QA_SYSTEM_PROMPT` in `src/chain.py:69-81`), explicit `[Page X]` / `[File: filename, Page X]` citation rules, and preservation of retrieved `Document` chunks in all outputs.

## Layers

**Presentation Layer:**
- Purpose: Renders the interactive chat experience, sidebar hyperparameters, knowledge base status, and collapsible source chunk/score cards (`render_source_chunks` in `app.py:448-478`).
- Location: `app.py`
- Contains: Custom CSS injection, `st.session_state` management, PDF temp-file handling, automatic chain rebuild on config drift, and LLM quota fallback loop (`app.py:514-555`).
- Depends on: `src/config.py`, `src/ingestion.py`, `src/chain.py`
- Used by: End users via browser (`streamlit run app.py`)

**Interoperability Layer (MCP):**
- Purpose: Exposes Vidya's persistent ChromaDB index as read-only tools for external AI coding agents (Cursor, Claude Desktop, FastMCP inspector).
- Location: `src/mcp_server.py`
- Contains: `FastMCP` / `MCPServer` instance (`mcp`), `_ensure_active_api_key()`, `search_documents()`, and `list_indexed_documents()`.
- Depends on: `src/config.py`, `src/ingestion.py`, `src/chain.py`
- Used by: External MCP clients over stdio or `mcp dev src/mcp_server.py`

**Reasoning & Retrieval Layer:**
- Purpose: Builds the hybrid retriever and multi-turn conversational RAG runnable.
- Location: `src/chain.py`
- Contains: `CONTEXTUALIZE_Q_PROMPT`, `QA_PROMPT`, `get_llm()`, `build_hybrid_retriever()`, and `build_rag_chain()`.
- Depends on: `src/config.py`, `src/ingestion.py` (`get_all_documents_from_vectorstore`), LangChain (`langchain` with `langchain_classic` fallback), `BM25Retriever`, `FlashrankRerank`, `ChatGoogleGenerativeAI`.
- Used by: `app.py` (`build_rag_chain`) and `src/mcp_server.py` (`build_hybrid_retriever`)

**Ingestion & Persistence Layer:**
- Purpose: Converts PDF files into normalized, chunked `Document` objects and manages ChromaDB persistence, batched embedding writes, and collection resets.
- Location: `src/ingestion.py`
- Contains: `load_pdf()`, `chunk_documents()`, `_ResilientGoogleEmbeddings`, `get_embeddings()`, `_clear_collection_entries()`, `create_or_update_vectorstore()`, `get_vectorstore()`, `get_all_documents_from_vectorstore()`, `clear_vectorstore()`.
- Depends on: `src/config.py`, `PyPDFLoader`, `RecursiveCharacterTextSplitter`, `GoogleGenerativeAIEmbeddings`, `Chroma`, `chromadb`.
- Used by: `app.py`, `src/chain.py`, `src/mcp_server.py`, `tests/test_sanity.py`

**Configuration Layer:**
- Purpose: Centralizes directory paths, `.env` loading, model defaults, legacy model aliases, chunking/retrieval constants, and API key checks.
- Location: `src/config.py`
- Contains: `BASE_DIR`, `DATA_DIR`, `CHROMA_DIR`, `UPLOADS_DIR`, `_LEGACY_LLM_ALIASES`, `_LEGACY_EMBEDDING_ALIASES`, `AVAILABLE_LLM_MODELS`, `AVAILABLE_EMBEDDING_MODELS`, `get_active_api_key()`, `is_api_key_configured()`.
- Depends on: `python-dotenv`, `pathlib`, `os`
- Used by: All modules in `src/`, `app.py`, and `tests/`

## Data Flow

### Primary Request Path (Conversational Q&A in Streamlit)

1. User submits a query in `st.chat_input` (`app.py:494-504`), appending the message to `st.session_state.messages`.
2. `app.py` invokes `st.session_state.rag_chain.invoke({"input": user_prompt, "chat_history": st.session_state.chat_history})` (`app.py:510-515`), with automatic fallback across `AVAILABLE_LLM_MODELS` if a `429`/`503` quota error occurs (`app.py:516-555`).
3. `create_history_aware_retriever` (`src/chain.py:208-212`) uses `CONTEXTUALIZE_Q_PROMPT` and the Gemini LLM (`temperature=0.0`) to reformulate follow-up queries into standalone search queries.
4. `build_hybrid_retriever` (`src/chain.py:114-166`) executes dense similarity search against `Chroma` (`fetch_k = max(candidate_k, retrieval_k)` when reranking) and sparse lexical search via `BM25Retriever` (reconstructed from ChromaDB via `get_all_documents_from_vectorstore` at `src/chain.py:151`), merging rankings via `EnsembleRetriever` RRF weights (`dense_weight`, `sparse_weight`).
5. When `use_reranker=True`, `ContextualCompressionRetriever` applies `FlashrankRerank` (`ms-marco-MiniLM-L-12-v2`, `top_n=retrieval_k`) (`src/chain.py:159-164`), attaching `relevance_score` to each chunk's metadata.
6. `create_stuff_documents_chain` (`src/chain.py:215-218`) injects the top-K chunks into `QA_PROMPT` and invokes Gemini (`temperature=0.0`) to produce a citation-backed answer or the explicit insufficient-context fallback.
7. `create_retrieval_chain` returns `{"answer": ..., "context": [...]}`; `app.py` renders the markdown answer, displays inspectable source cards via `render_source_chunks(retrieved_docs)` (`app.py:448-478`), and appends `HumanMessage`/`AIMessage` to `st.session_state.chat_history` (`app.py:576-577`).

### Document Ingestion Flow

1. User uploads PDF(s) in the Streamlit sidebar (`app.py:194-199`) and clicks `Ingest & Index Document(s)` (`app.py:253-254`).
2. `app.py` writes each uploaded buffer to a temporary `.pdf` file (`app.py:266-268`), calls `load_pdf(tmp_path)` (`src/ingestion.py:31-57`) to extract 1-indexed pages, overwrites `source` and `file_name` metadata with the original uploaded filename (`app.py:272-274`), and deletes the temp file.
3. `chunk_documents()` (`src/ingestion.py:60-101`) splits pages with `RecursiveCharacterTextSplitter` (`chunk_size`, `chunk_overlap`, default `1000`/`200`) and stamps `chunk_index` and `total_chunks`.
4. `create_or_update_vectorstore()` (`src/ingestion.py:173-248`) clears prior collection entries if `replace_existing=True`, embeds chunks in batches of `80` via `_ResilientGoogleEmbeddings` (falling back across `AVAILABLE_EMBEDDING_MODELS` on `429`/`RESOURCE_EXHAUSTED` when replacing), and persists vectors plus `collection_metadata={"embedding_model": candidate_model}` into `data/chroma_db/`.
5. `app.py` builds a fresh `rag_chain` via `build_rag_chain()`, stores `vectorstore`, `rag_chain`, `chain_config`, and `indexed_docs_info` in `st.session_state`, resets chat history, and reruns the UI (`app.py:305-339`).

### MCP External Agent Search Flow

1. External MCP client launches `src/mcp_server.py` over stdio (`mcp_config.json.example`) and calls `search_documents(query, k=4, use_hybrid=True, use_reranker=True)` (`src/mcp_server.py:42-103`) or `list_indexed_documents()` (`src/mcp_server.py:106-158`).
2. `_ensure_active_api_key()` verifies `is_api_key_configured()` (`src/mcp_server.py:32-38`) and checks that `CHROMA_DIR` is non-empty.
3. `get_vectorstore(persist_directory=CHROMA_DIR)` (`src/ingestion.py:251-279`) inspects the Chroma collection's stored `embedding_model` metadata so query embeddings match the model used during ingestion.
4. `build_hybrid_retriever()` runs dense + BM25 RRF + optional FlashRank reranking without needing an LLM call, formatting chunks with `source`, `page`, `chunk_index`, `total_chunks`, and `relevance_score`.

**State Management:**
- **UI Session State (`app.py:132-148`):** Ephemeral per-browser-session state stored in `st.session_state` (`chat_history`, `messages`, `vectorstore`, `rag_chain`, `indexed_docs_info`, `chain_config`).
- **Disk Persistence (`data/chroma_db/`):** Durable SQLite + HNSW vector index managed by ChromaDB; collection metadata persists `embedding_model` (`src/ingestion.py:225`) for cross-session and MCP reconstruction.
- **In-Memory Sparse Index (`src/chain.py:151-153`):** `BM25Retriever` is built on demand in memory from `get_all_documents_from_vectorstore(vectorstore)` whenever `build_hybrid_retriever()` is invoked.

## Key Abstractions

**Grounded Retrieval Chain (`build_rag_chain`):**
- Purpose: Encapsulates query contextualization, hybrid retrieval, and zero-temperature grounded synthesis into a single LangChain Runnable returning `{"answer", "context"}`.
- Examples: `src/chain.py:169-226`, `app.py:305-315`
- Pattern: LCEL composition (`create_history_aware_retriever` + `create_stuff_documents_chain` + `create_retrieval_chain`)

**Hybrid Reranked Retriever (`build_hybrid_retriever`):**
- Purpose: Unifies dense vector similarity, BM25 lexical matching (RRF), and FlashRank cross-encoder reranking behind LangChain's `BaseRetriever` interface.
- Examples: `src/chain.py:114-166`, `src/mcp_server.py:73-78`, `tests/test_sanity.py:97-103`
- Pattern: Decorator/Wrapper composition (`Chroma.as_retriever` + `BM25Retriever` → `EnsembleRetriever` → `ContextualCompressionRetriever` with `FlashrankRerank`)

**Resilient Embedding Wrapper (`_ResilientGoogleEmbeddings`):**
- Purpose: Subclasses `GoogleGenerativeAIEmbeddings` to sanitize query text and retry transient `500`/`429`/`INTERNAL`/`RESOURCE_EXHAUSTED` errors with exponential backoff (`2s`, `4s`).
- Examples: `src/ingestion.py:104-126`
- Pattern: Inheritance + retry wrapper around `embed_query`

**Lineage-Enriched `Document` Metadata:**
- Purpose: Guarantees every retrieved chunk carries human-readable provenance (`source`, `file_name`, 1-indexed `page`, `chunk_index`, `total_chunks`, and optional `relevance_score`).
- Examples: `src/ingestion.py:51-55`, `src/ingestion.py:97-99`, `app.py:456-466`, `src/mcp_server.py:86-96`
- Pattern: Metadata enrichment pipeline preserved end-to-end across storage, retrieval, UI rendering, and MCP formatting

## Entry Points

**Streamlit Web Application:**
- Location: `app.py`
- Triggers: `streamlit run app.py`
- Responsibilities: Initializes session state, renders sidebar controls and hero UI, ingests uploaded PDFs, auto-rebuilds chains on sidebar parameter changes, and runs interactive multi-turn Q&A.

**FastMCP Stdio Server:**
- Location: `src/mcp_server.py`
- Triggers: `python src/mcp_server.py` (stdio MCP transport) or `mcp dev src/mcp_server.py`
- Responsibilities: Prepends `PROJECT_ROOT` to `sys.path` (`src/mcp_server.py:14-16`), initializes `FastMCP("Vidya-Document-Intelligence")`, and serves `search_documents` and `list_indexed_documents`.

**Offline Sanity Test Runner:**
- Location: `tests/test_sanity.py`
- Triggers: `python tests/test_sanity.py`
- Responsibilities: Validates module imports, chunking/metadata preservation, prompt guardrails, MCP tool registration, and BM25 + RRF hybrid ranking offline.

**Gemini Quota Diagnostic CLI:**
- Location: `tests/check_gemini_quota.py`
- Triggers: `python tests/check_gemini_quota.py [--all-models]`
- Responsibilities: Probes live Gemini LLM/embedding models, token limits, and quota errors using `google.genai.Client`.

## Architectural Constraints

- **Threading / Concurrency:** `app.py` runs within Streamlit's single-session script rerun model with synchronous `time.sleep` retry loops (`src/ingestion.py:124`, `src/ingestion.py:235`); `src/mcp_server.py` runs a synchronous stdio MCP loop and reconstructs `BM25Retriever` per `search_documents` invocation (`src/mcp_server.py:73-79`).
- **Global State & Import Side Effects:**
  - Importing `src/config.py` eagerly executes `DATA_DIR.mkdir`, `CHROMA_DIR.mkdir`, `UPLOADS_DIR.mkdir` (`src/config.py:19-21`), calls `load_dotenv(dotenv_path=BASE_DIR / ".env")` (`src/config.py:24`), and caches `GEMINI_API_KEY` at module load (`src/config.py:28`).
  - Importing `src/mcp_server.py` mutates `sys.path` (`src/mcp_server.py:14-16`) and creates module-level `mcp = FastMCP(...)` (`src/mcp_server.py:28`).
- **Circular Imports:** No circular imports exist; dependency graph is strictly acyclic (`app.py` and `src/mcp_server.py` → `src/chain.py` → `src/ingestion.py` → `src/config.py`). Maintain this DAG when adding modules.
- **Windows SQLite File Locking:** ChromaDB holds open SQLite handles on Windows; `clear_vectorstore()` (`src/ingestion.py:309-324`) and `_clear_collection_entries()` (`src/ingestion.py:146-170`) must handle `PermissionError` by deleting collections via `chromadb.PersistentClient` instead of relying solely on `shutil.rmtree`, and `app.py:292` clears `st.session_state.vectorstore = None` prior to replacement.
- **Zero-Hallucination & Inspectability Invariant:** `DEFAULT_TEMPERATURE` must stay `0.0`, and retrieval chains must always return `context` documents alongside `answer` (`AGENTS.md`).

## Anti-Patterns

### Hardcoding Paths, Model Names, or API Keys Outside `src/config.py`

**What happens:** Scattering `data/chroma_db` paths, raw model strings, or direct `os.getenv("GEMINI_API_KEY")` calls across `app.py`, `src/chain.py`, or `src/mcp_server.py`.
**Why it's wrong:** Breaks single-source configuration, bypasses legacy model alias normalization (`_LEGACY_LLM_ALIASES`, `_LEGACY_EMBEDDING_ALIASES`), and breaks `GOOGLE_API_KEY` fallback resolution (`get_active_api_key()`).
**Do this instead:** Import all paths, hyperparameters, model lists, and `get_active_api_key()` / `is_api_key_configured()` from `src/config.py`.

### Putting Ingestion or Vector Math Directly in `app.py` or `src/mcp_server.py`

**What happens:** Writing `PyPDFLoader`, `RecursiveCharacterTextSplitter`, or `chromadb.PersistentClient` queries directly inside UI callbacks or MCP tools, or stripping `context` documents from chain responses.
**Why it's wrong:** Violates layer boundaries in `AGENTS.md`, duplicates batching/rate-limit/metadata normalization logic, and breaks UI chunk inspection (`render_source_chunks` in `app.py:448-478`).
**Do this instead:** Add reusable ingestion/storage helpers in `src/ingestion.py` and retrieval/chain logic in `src/chain.py`, keeping `app.py` focused on presentation and `src/mcp_server.py` on tool serialization. Note: `app.py:300-302` currently peeks at `vectorstore._embedding_function`; avoid adding further private attribute access in `app.py`.

### Deleting `data/chroma_db/` with Raw `shutil.rmtree` Without Handle Cleanup

**What happens:** Calling `shutil.rmtree(CHROMA_DIR)` directly when a Chroma collection is open in memory.
**Why it's wrong:** Triggers `PermissionError` on Windows due to open SQLite file handles.
**Do this instead:** Clear references (`st.session_state.vectorstore = None` in `app.py:292`) and use `clear_vectorstore()` or `_clear_collection_entries()` in `src/ingestion.py:146-170, 309-324`.

## Error Handling

**Strategy:** Resilient retry + model fallback for external Google GenAI transient/quota failures, and defensive user-facing error strings at the UI and MCP boundaries.

**Patterns:**
- **Embedding Query Retries:** `_ResilientGoogleEmbeddings.embed_query()` (`src/ingestion.py:107-126`) retries `500`, `429`, `INTERNAL`, and `RESOURCE_EXHAUSTED` up to 3 attempts with `2 ** (attempt + 1)` second backoff using a fresh client instance.
- **Batched Ingestion Backoff & Model Fallback:** `create_or_update_vectorstore()` (`src/ingestion.py:208-245`) sleeps `62s` on per-minute `429` limits and iterates through `AVAILABLE_EMBEDDING_MODELS` on per-day quota exhaustion when `replace_existing=True`.
- **LLM Quota Auto-Fallback:** `app.py:516-555` catches `429`/`RESOURCE_EXHAUSTED`/`503`/`UNAVAILABLE` (excluding embedding errors), rebuilds the chain with alternate models in `AVAILABLE_LLM_MODELS`, and surfaces an `st.info` notice.
- **MCP Boundary Containment:** Both `search_documents()` and `list_indexed_documents()` (`src/mcp_server.py:62-103, 115-158`) wrap execution in `try/except Exception` and return human-readable error messages instead of crashing the stdio transport.
- **SDK Version Compatibility Fallbacks:** `src/chain.py:18-33` falls back from `langchain` to `langchain_classic` for chains/retrievers; `src/mcp_server.py:18-21` falls back from `mcp.server.fastmcp.FastMCP` to `mcp.server.mcpserver.MCPServer`.

## Cross-Cutting Concerns

**Logging:** No structured `logging` module is configured; diagnostics use `print()` in CLI scripts (`tests/test_sanity.py`, `tests/check_gemini_quota.py`) and Streamlit UI alerts (`st.success`, `st.info`, `st.warning`, `st.error`) in `app.py`.
**Validation:** API key presence is validated via `is_api_key_configured()` (`src/config.py:82-85`) before GenAI calls; PDF existence is validated via `Path.exists()` (`src/ingestion.py:42-43`); empty ChromaDB state is checked in `src/mcp_server.py:65, 118` and `app.py:498`.
**Authentication:** Single-tenant API key authentication (`GEMINI_API_KEY` or `GOOGLE_API_KEY`) loaded from `.env` (`.env` file present - contains environment configuration) or entered in memory via the Streamlit sidebar (`app.py:162-166`).

---

*Architecture analysis: 2026-12-06*
