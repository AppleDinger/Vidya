---
last_mapped_commit: b2eae65f7ce1cf53700237ab5984dd028091efbd
last_mapped_at: 2026-12-06
---
# Codebase Concerns

**Analysis Date:** 2026-12-06

## Tech Debt

**Hardcoded Chroma Directory & Dead Upload Directory (`src/config.py`, `.env.example`, `app.py`):**
- Issue: `.env.example` advertises `CHROMA_PERSIST_DIRECTORY=./data/chroma_db`, but `src/config.py` (`CHROMA_DIR = DATA_DIR / "chroma_db"`) never reads `CHROMA_PERSIST_DIRECTORY`. Additionally, `UPLOADS_DIR` is created on import in `src/config.py` and imported in `app.py`, yet `app.py` writes uploads to `tempfile.NamedTemporaryFile` and never uses `UPLOADS_DIR`.
- Files: `src/config.py` (lines 15–21), `.env.example` (line 24), `app.py` (lines 24, 266–282)
- Impact: Changing `CHROMA_PERSIST_DIRECTORY` in `.env` has no effect in either the Streamlit app or MCP server; unused `data/uploads/` directory is created unconditionally.
- Fix approach: Read `os.getenv("CHROMA_PERSIST_DIRECTORY")` in `src/config.py` with fallback to `DATA_DIR / "chroma_db"`, and either remove `UPLOADS_DIR` or standardize temporary PDF handling.

**Legacy LangChain Compatibility Shim (`src/chain.py`, `requirements.txt`):**
- Issue: `src/chain.py` imports `create_history_aware_retriever`, `create_retrieval_chain`, `create_stuff_documents_chain`, `EnsembleRetriever`, and `ContextualCompressionRetriever` via a `try/except` fallback into `langchain_classic` (`1.0.8` installed alongside `langchain 1.4.7`), because `langchain>=1.0` removed `langchain.chains` and `langchain.retrievers`. `langchain-classic` and `langchain-text-splitters` are not declared in `requirements.txt`.
- Files: `src/chain.py` (lines 18–33), `src/ingestion.py` (line 16), `requirements.txt` (lines 1–11)
- Impact: Core retrieval and RAG chain orchestration relies on an undeclared, legacy compatibility package rather than native LangChain v1 LCEL runnables.
- Fix approach: Migrate chain and retriever composition to native `langchain_core` LCEL runnables (or explicitly pin `langchain-classic` and `langchain-text-splitters` in `requirements.txt`).

**Documentation & Model Alias Drift (`src/config.py`, `src/ingestion.py`, `.env.example`, `README.md`, `AGENTS.md`):**
- Issue: Model names, docstrings, and test instructions are inconsistent across the repository:
  - `.env.example` lists `gemini-2.5-pro` and `gemini-2.5-flash-lite` as supported `GEMINI_MODEL_NAME` values, while `src/config.py` (`_LEGACY_LLM_ALIASES`) silently remaps both to `gemini-2.5-flash`.
  - `CHANGELOG.md` and `PROGRESS.md` cite `gemini-3.1-pro-preview` and `gemini-2.5-flash-lite`, whereas `src/config.py` (`AVAILABLE_LLM_MODELS`) defines `["gemini-2.5-flash", "gemini-3-flash-preview", "gemini-flash-latest"]`.
  - `src/ingestion.py` module docstring, `tests/test_sanity.py`, and `PROGRESS.md` still reference `text-embedding-004`, while `app.py` hero badges hardcode `Google Gemini 2.5` and `gemini-embedding-001`.
  - `README.md`, `AGENTS.md`, `CHANGELOG.md`, and `PROGRESS.md` instruct running `python test_sanity.py` at the repository root, but the script lives at `tests/test_sanity.py`.
- Files: `src/config.py` (lines 33–59), `src/ingestion.py` (line 5), `src/chain.py` (line 98), `app.py` (lines 426–427), `.env.example` (line 17), `README.md` (line 112), `AGENTS.md` (line 57), `tests/test_sanity.py` (line 23)
- Impact: Misleads operators and automated workflows regarding valid model choices, active embedding models, and the test entry point path.
- Fix approach: Align `.env.example`, docstrings, `README.md`, and `AGENTS.md` with `src/config.py` and `tests/test_sanity.py`; render active model badges dynamically in `app.py`.

**Unbounded Conversation History & Missing Token Budgeting (`app.py`, `src/chain.py`):**
- Issue: `st.session_state.chat_history` appends every `HumanMessage` and `AIMessage` without sliding-window truncation or summarization, and `build_rag_chain` performs no token count check (`count_tokens` or character budget) before stuffing `retrieval_k` chunks plus full `chat_history` into `QA_PROMPT`.
- Files: `app.py` (lines 575–577), `src/chain.py` (lines 69–89, 215–218)
- Impact: Long multi-turn sessions inflate input token consumption linearly, increasing latency, API cost, and Free Tier `429 RESOURCE_EXHAUSTED` failures.
- Fix approach: Enforce a configurable turn window (e.g., last 6–10 messages) on `chat_history` before invoking the chain and add a prompt token budget guard in `src/chain.py`.

**Asymmetric Embedding Retry & Incomplete Error Resilience (`src/ingestion.py`):**
- Issue: `_ResilientGoogleEmbeddings` only overrides `embed_query` for transient `500`/`429` exponential backoff; `embed_documents` (used during PDF batch indexing) is not wrapped. Meanwhile, `create_or_update_vectorstore` only retries `429` rate limits (excluding `PerDay`), so transient `500 INTERNAL` errors during `Chroma.from_documents` or `add_documents` fail immediately.
- Files: `src/ingestion.py` (lines 104–126, 217–237)
- Impact: Transient Google API `500` errors abort multi-page PDF ingestion mid-batch after earlier batches have already mutated ChromaDB.
- Fix approach: Wrap `embed_documents` in `_ResilientGoogleEmbeddings` with the same transient `500`/`429` retry and backoff logic, and centralize retry behavior in one place.

## Known Bugs

**Crash on Empty or Image-Only PDFs (`src/ingestion.py`, `app.py`):**
- Symptoms: Uploading a scanned/image-only PDF or empty PDF raises an unhandled `AssertionError` (`assert vectorstore is not None`) instead of a descriptive error message.
- Files: `src/ingestion.py` (lines 215–239), `app.py` (lines 285–299)
- Trigger: Upload a PDF with zero extractable text via `PyPDFLoader` (`chunks == []`). The `for start in range(0, len(chunks), batch_size)` loop does not execute, leaving `vectorstore` as `None`.
- Workaround: None; ensure uploaded PDFs contain selectable text before indexing.
- Fix approach: Guard `if not chunks: raise ValueError("No extractable text found in the uploaded PDF(s).")` at the start of `create_or_update_vectorstore` and handle empty text in `app.py`.

**Fallback LLM Desync in Streamlit UI & `chain_config` (`app.py`):**
- Symptoms: After a `429`/`503` error triggers automatic fallback to another model in `AVAILABLE_LLM_MODELS`, the sidebar `System Specs` still displays the original failed `selected_llm_model`, and adjusting any sidebar slider or toggle silently rebuilds `rag_chain` back onto the quota-exhausted model.
- Files: `app.py` (lines 345–368, 381, 528–555)
- Trigger: Ask a question when `selected_llm_model` hits `429`/`503` so `fallback_chain` is saved to `st.session_state.rag_chain` without updating `st.session_state.chain_config` or `active_model` in session state.
- Workaround: Manually select the fallback model in the sidebar `LLM Engine` dropdown.
- Fix approach: Persist the active fallback model in `st.session_state` and synchronize `st.session_state.chain_config` and `System Specs` display whenever auto-fallback occurs.

**Destructive Knowledge Base Wipe Before Ingestion Succeeds (`src/ingestion.py`):**
- Symptoms: When `replace_existing=True`, a failed ingestion (e.g., invalid API key, network timeout, or daily quota exhaustion across all candidate embedding models) leaves the previously indexed ChromaDB collection permanently deleted.
- Files: `src/ingestion.py` (lines 208–248)
- Trigger: Click `Ingest & Index Document(s)` with `Append to existing knowledge base` unchecked while all candidate embedding models fail or error out. `_clear_collection_entries` runs at line 211 before `Chroma.from_documents` attempts any embedding call.
- Workaround: Re-upload and re-index the prior PDFs manually.
- Fix approach: Embed into a staging collection or validate embeddings on the first batch before replacing/swapping the active collection.

**Append Mode Metadata & Embedding Model Mismatch (`app.py`, `src/ingestion.py`):**
- Symptoms: Enabling `Append to existing knowledge base` overwrites `st.session_state.indexed_docs_info` with only the newly uploaded file(s), restarts `chunk_index` at `1` across the new batch, and does not check whether the existing Chroma collection used a different embedding model.
- Files: `app.py` (lines 200–204, 293–302, 327–332), `src/ingestion.py` (lines 97–99, 200–228)
- Trigger: Index Document A, check `Append to existing knowledge base`, switch `Embedding Engine` or upload Document B, and click ingest.
- Workaround: Leave `Append to existing knowledge base` unchecked and upload all PDFs together in a single batch.
- Fix approach: Read existing collection metadata (`embedding_model`) when `replace_existing=False`, reject or re-index on model mismatch, compute `chunk_index` per document, and derive `indexed_docs_info` from the persisted Chroma collection.

**Persisted ChromaDB Ignored on Streamlit Startup (`app.py`):**
- Symptoms: Reloading the browser tab or restarting Streamlit resets `st.session_state.vectorstore` and `st.session_state.rag_chain` to `None`, hiding already-persisted `data/chroma_db/` collections and forcing users to re-upload and re-embed PDFs.
- Files: `app.py` (lines 27–32, 138–145, 439), `src/ingestion.py` (lines 251–279)
- Trigger: Refresh the Streamlit page after indexing a PDF; `app.py` never imports or calls `get_vectorstore(CHROMA_DIR)`.
- Workaround: Query persisted documents via the MCP server (`src/mcp_server.py`) or re-upload the PDFs in the UI.
- Fix approach: On startup (when `st.session_state.vectorstore is None` and `CHROMA_DIR` has a non-empty collection and an API key is configured), load `get_vectorstore(CHROMA_DIR)`, reconstruct `indexed_docs_info` from collection metadata, and initialize `rag_chain`.

## Security Considerations

**HTML Injection / XSS in Collapsible Chunk Inspector (`app.py`):**
- Risk: `render_source_chunks` interpolates `file_name` and untrusted PDF text (`doc.page_content`) directly into raw HTML passed to `st.markdown(..., unsafe_allow_html=True)` without HTML escaping. Maliciously crafted PDFs containing `<script>`, `<img onerror=...>`, or HTML tags—as well as legitimate technical PDFs containing `<...>` syntax—can execute injected markup or corrupt DOM layout.
- Files: `app.py` (lines 468–478)
- Current mitigation: None; `doc.page_content` is interpolated raw.
- Recommendations: Escape `file_name` and `doc.page_content` with `html.escape()` before embedding in `.source-chunk-card`, or render chunk content using native `st.text` / escaped `st.code` inside the expander.

**Sensitive File & Error Exposure Controls (`app.py`, `src/mcp_server.py`, `.env`):**
- Risk: `.env` exists in the repository root (properly listed in `.gitignore`, contents not inspected). In `app.py`, raw exception messages (`str(e)`) are rendered directly to the UI (`st.error`, `st.code`) and in `src/mcp_server.py` returned to external MCP clients, which could expose upstream HTTP headers, endpoints, or internal filesystem paths.
- Files: `.gitignore` (lines 1–5), `app.py` (lines 162–166, 342, 588–592), `src/mcp_server.py` (lines 102–103, 157–158)
- Current mitigation: `.env`, `.env.local`, `.streamlit/secrets.toml`, and `data/chroma_db/` are excluded in `.gitignore`; sidebar API key field uses `type="password"`.
- Recommendations: Sanitize exception strings before surfacing them to UI or MCP clients, and log full tracebacks to server-side `logging` instead.

**Unvalidated MCP Tool Arguments (`src/mcp_server.py`):**
- Risk: `search_documents` accepts an unbounded integer `k` without range validation (`k <= 0` or excessively large `k`), which can cause ChromaDB/FlashRank errors or excessive memory allocation when invoked by external agents.
- Files: `src/mcp_server.py` (lines 42–79)
- Current mitigation: Outer `try/except` catches raised errors and returns a string error message.
- Recommendations: Clamp or validate `k` (e.g., `1 <= k <= 20`) and reject empty/whitespace-only `query` strings before invoking embeddings and retrieval.

## Performance Bottlenecks

**Full-Corpus ChromaDB Read & BM25 Rebuild Per Request (`src/chain.py`, `src/ingestion.py`, `src/mcp_server.py`):**
- Problem: Every call to `build_hybrid_retriever` (triggered on every MCP `search_documents` call, every sidebar setting change, and every fallback LLM rebuild) reads all documents and metadata from ChromaDB (`get_all_documents_from_vectorstore`) and rebuilds `BM25Retriever.from_documents` from scratch in Python memory.
- Files: `src/chain.py` (lines 150–157), `src/ingestion.py` (lines 282–306), `src/mcp_server.py` (lines 72–79)
- Cause: No module-level or session-level caching of the `Chroma` client, `corpus_docs`, or `BM25Retriever` index.
- Improvement path: Cache the `BM25Retriever` and document corpus keyed by collection state/version (invalidating on ingestion or reset) and reuse a cached `Chroma` instance across MCP calls.

**FlashRank ONNX Cross-Encoder Reloaded Repeatedly (`src/chain.py`, `src/mcp_server.py`):**
- Problem: `FlashrankRerank(model=reranker_model, top_n=retrieval_k)` is instantiated inside `build_hybrid_retriever` on every MCP `search_documents` call and every Streamlit chain rebuild.
- Files: `src/chain.py` (lines 159–164), `src/mcp_server.py` (lines 73–78), `app.py` (lines 357, 532)
- Cause: `FlashrankRerank` initializes the local ONNX runtime session (`ms-marco-MiniLM-L-12-v2`) per instance instead of sharing a cached ranker/compressor.
- Improvement path: Cache the underlying FlashRank `Ranker` or `FlashrankRerank` instance by `(reranker_model, top_n)` (e.g., `functools.lru_cache` or `st.cache_resource`).

**Redundant LLM Query-Reformulation Call on Single-Turn Queries (`src/chain.py`):**
- Problem: `create_history_aware_retriever` calls the Gemini LLM via `CONTEXTUALIZE_Q_PROMPT` on every query, even when `chat_history` is empty (`[]`) on the first turn.
- Files: `src/chain.py` (lines 55–66, 208–212)
- Cause: `create_history_aware_retriever` unconditionally invokes the contextualization chain unless bypassed or short-circuited on empty history.
- Improvement path: Skip LLM reformulation when `not chat_history`, cutting first-turn latency and Gemini API request quota usage in half.

**Synchronous 62-Second Sleep Blocking Streamlit Thread (`src/ingestion.py`):**
- Problem: On Gemini Free Tier `429` rate limits during batched ingestion, `create_or_update_vectorstore` executes `time.sleep(62)` synchronously for up to two retries (`124s+`) with no UI progress callback.
- Files: `src/ingestion.py` (lines 234–235)
- Cause: Blocking sleep loop inside `create_or_update_vectorstore` with no progress hook or exponential/header-derived backoff (`retryDelay`).
- Improvement path: Parse `retryDelay` from the API error payload when available and pass an optional status callback from `app.py` so users see countdown/batch progress.

**Unnecessary API Key Check & Full Payload Fetch in `list_indexed_documents` (`src/mcp_server.py`):**
- Problem: `list_indexed_documents` enforces `_ensure_active_api_key()` and calls `vectorstore.get()` (which defaults to fetching full chunk text `documents` alongside `metadatas`) even though listing filenames and page counts uses only local SQLite/Chroma metadata.
- Files: `src/mcp_server.py` (lines 116–124)
- Cause: Reuses `get_vectorstore()` (which initializes `GoogleGenerativeAIEmbeddings`) and omits `include=["metadatas"]`.
- Improvement path: Query `chromadb.PersistentClient(path=str(CHROMA_DIR)).get_collection(...).get(include=["metadatas"])` directly without requiring a Gemini API key or loading document text bodies.

## Fragile Areas

**ChromaDB Collection Cleanup & Windows SQLite File Locks (`src/ingestion.py`):**
- Files: `src/ingestion.py` (lines 146–171, 309–324)
- Why fragile: `_clear_collection_entries` and `clear_vectorstore` wrap `chromadb.PersistentClient` deletion, `existing.delete()`, and `shutil.rmtree` in nested `try/except Exception` fallbacks to work around Windows SQLite file locks. Silently falling through masks real I/O or schema errors and can destroy unrelated collections in `CHROMA_DIR`.
- Safe modification: Log caught exceptions explicitly, avoid swallowing unexpected errors, and keep collection-level deletion isolated from directory-wide `shutil.rmtree`.
- Test coverage: Untested (`tests/test_sanity.py` does not exercise `clear_vectorstore` or `_clear_collection_entries`).

**LangChain & FastMCP Cross-Version Import Shims (`src/chain.py`, `src/mcp_server.py`):**
- Files: `src/chain.py` (lines 18–33), `src/mcp_server.py` (lines 18–21)
- Why fragile: Both modules rely on runtime `ImportError` fallbacks (`langchain.chains` vs. `langchain_classic.chains`; `mcp.server.fastmcp.FastMCP` vs. `mcp.server.mcpserver.MCPServer`). Upstream minor/major releases can alter keyword arguments or return types (e.g., `EnsembleRetriever` weights/RRF behavior or `MCPServer` decorator signatures) without failing import.
- Safe modification: Pin verified compatible versions in `requirements.txt` and run `tests/test_sanity.py` plus MCP tool invocation checks after any dependency upgrade.
- Test coverage: Partial (`test_imports` and `test_mcp_server` verify import and tool registration, not end-to-end `MCPServer` transport or `create_retrieval_chain` execution).

**Google Gemini Error-String Substring Matching (`src/ingestion.py`, `app.py`):**
- Files: `src/ingestion.py` (lines 120–122, 232–233, 243), `app.py` (lines 518–522, 581, 590)
- Why fragile: Retry, model fallback, and UI error classification inspect `str(exc)` for substrings (`"429"`, `"500"`, `"503"`, `"RESOURCE_EXHAUSTED"`, `"PerDay"`, `"embedding"`). Changes to `google-genai` or `langchain-google-genai` exception formatting silently break rate-limit fallback and daily-quota detection.
- Safe modification: Inspect structured HTTP status codes / exception attributes from `google.genai.errors.APIError` where available before falling back to string matching.
- Test coverage: Untested.

## Scaling Limits

**In-Memory BM25 Corpus Reconstruction (`src/chain.py`, `src/ingestion.py`):**
- Current capacity: Verified at ~165 chunks (single 20-page PDF `assets/Partially_Hybrid_PQC_Auth.pdf`).
- Limit: `vectorstore.get(include=["documents", "metadatas"])` loads the entire collection into Python RAM and re-tokenizes all chunks for BM25 on every chain construction or MCP `search_documents` call. At tens of thousands of chunks or multi-document repositories, per-query latency and memory usage degrade linearly (`O(N_chunks)`).
- Scaling path: Persist/cache the BM25 index incrementally on ingestion and migrate from local in-process Chroma + BM25 to an indexed hybrid vector database if corpus size grows beyond single-machine memory limits.

**Single Local ChromaDB Collection Without Document Isolation (`src/ingestion.py`, `src/mcp_server.py`):**
- Current capacity: Single shared collection `"vidya_collection"` in `data/chroma_db/`.
- Limit: Concurrent Streamlit sessions or simultaneous Streamlit + MCP writes against the same local SQLite-backed `CHROMA_DIR` risk write contention (`OperationalError: database is locked`) and cross-user data leakage in multi-user deployments (`v0.6`).
- Scaling path: Scope collections per workspace/document set or session for multi-tenant cloud deployment, and separate read/write access patterns.

**Gemini Free Tier Ingestion & Query Throughput (`src/config.py`, `src/ingestion.py`):**
- Current capacity: `batch_size=80` chunks per embedding call; up to 2 LLM calls per conversational turn (query reformulation + grounded QA).
- Limit: Large PDFs (>100–200 chunks) or rapid multi-turn evaluation runs hit Gemini Free Tier RPM/RPD limits, triggering 62-second stalls or daily quota exhaustion.
- Scaling path: Cache embeddings/datasets locally for evaluation (`v0.5`), avoid unnecessary query-reformulation calls when `chat_history` is empty, and support paid tier or local/alternative embedding providers for high-volume workloads.

## Dependencies at Risk

**Unpinned `requirements.txt` & Missing Direct Dependencies (`requirements.txt`):**
- Risk: Every dependency uses unbounded `>=` lower bounds (e.g., `langchain>=0.3.0`, `chromadb>=0.5.0`, `mcp[cli]`) with no lockfile (`requirements.lock` / `constraints.txt`). Furthermore, `langchain-classic`, `langchain-text-splitters`, `langchain-core`, and `google-genai` (used directly in `src/chain.py`, `src/ingestion.py`, `app.py`, and `tests/check_gemini_quota.py`) are absent from `requirements.txt` and resolve only transitively.
- Impact: Fresh installations (`v0.6` Docker / Streamlit Community Cloud) can pull breaking upstream versions (such as `langchain 1.x` or `mcp 2.x` API shifts) or fail if transitive dependency trees change.
- Migration plan: Add explicit direct dependencies (`langchain-classic`, `langchain-text-splitters`, `langchain-core`, `google-genai`) and generate a pinned lockfile or upper-bounded `requirements.txt`.

**Preview & Alias Model Identifiers (`src/config.py`):**
- Risk: `AVAILABLE_LLM_MODELS` includes `"gemini-3-flash-preview"` and `"gemini-flash-latest"`, and `AVAILABLE_EMBEDDING_MODELS` includes `"models/gemini-embedding-2"` and `"models/gemini-embedding-2-preview"`. Preview endpoints and floating `-latest` aliases can be deprecated, renamed, or change quota tiers upstream without code changes.
- Impact: Model fallback in `app.py` or `create_or_update_vectorstore` can return `404 NOT_FOUND` or incompatible embedding dimensions.
- Migration plan: Validate available models dynamically or keep fallback lists updated to GA model identifiers, and verify embedding dimension compatibility before writing to an existing collection.

**Runtime Model Download Dependency in FlashRank (`src/chain.py`, `requirements.txt`):**
- Risk: `FlashrankRerank` (`flashrank>=0.2.9`, `0.2.10` installed) downloads the `ms-marco-MiniLM-L-12-v2` ONNX archive at runtime into a temp/cache directory if not pre-warmed.
- Impact: Cold starts in air-gapped, restricted-network, or ephemeral read-only containers (`v0.6`) will fail or stall on first retrieval when `use_reranker=True`.
- Migration plan: Pre-download and bake the FlashRank model cache into container images during `v0.6` Docker builds and add a graceful fallback to non-reranked results if model loading fails.

## Missing Critical Features

**Automated RAGAS Evaluation & Regression Harness (`v0.5` Scope):**
- Problem: `ragas` is not installed and no automated synthetic QA generator, Faithfulness / Answer Relevance / Context Recall / Context Precision scorer, or CI regression threshold gate exists yet.
- Blocks: Empirical measurement of retrieval/chunking/prompt changes before `v0.6` cloud deployment (tracked as `v0.5` Phases 2–4 in `.planning/ROADMAP.md`).

**Containerization & Deployment Configuration (`v0.6` Scope):**
- Problem: No `Dockerfile`, `docker-compose.yml`, `.streamlit/config.toml`, or CI workflow (`.github/workflows/`) exists in the repository.
- Blocks: Reproducible automated testing on pull requests and isolated production deployment.

**Collection Management UI (Per-Document Delete / Inspect) (`app.py`, `src/ingestion.py`):**
- Problem: Users can only wipe the entire ChromaDB store (`Reset Chat & Knowledge Base`) or overwrite on upload; there is no UI or MCP tool to list active persisted documents in the Streamlit sidebar on reload or delete a single document from a multi-PDF knowledge base.
- Blocks: Incremental multi-document knowledge base curation without re-indexing all PDFs.

## Test Coverage Gaps

**No `pytest` Runner or CI Test Workflow (`tests/test_sanity.py`):**
- What's not tested: Automated test discovery, parametrized fixtures, and CI execution (`pytest` is not installed; `tests/test_sanity.py` is a standalone `__main__` script of 5 smoke checks).
- Files: `tests/test_sanity.py` (lines 1–123)
- Risk: Regressions are not caught automatically on commits or PRs, and developers following `README.md` (`python test_sanity.py`) hit a missing-file error due to the `tests/` path mismatch.
- Priority: High

**PDF Extraction, ChromaDB Persistence & Resilience Logic (`src/ingestion.py`):**
- What's not tested: `load_pdf` (1-indexed page normalization, missing file error), `create_or_update_vectorstore` (batching, `429` retry, embedding fallback, empty chunk guard, `replace_existing=False`), `get_vectorstore`, `get_all_documents_from_vectorstore`, `_ResilientGoogleEmbeddings`, and `clear_vectorstore`.
- Files: `src/ingestion.py` (lines 31–57, 104–324)
- Risk: Empty-PDF `AssertionError`, Windows file-lock deletion bugs, and embedding model mismatch bugs go undetected until manual UI testing.
- Priority: High

**End-to-End `build_rag_chain`, Dense Retrieval & FlashRank Reranking (`src/chain.py`):**
- What's not tested: `test_hybrid_retriever_rrf` mocks `vectorstore` with a second `BM25Retriever` and sets `use_reranker=False`. Neither `FlashrankRerank` scoring, `ContextualCompressionRetriever`, `build_rag_chain` wiring, `create_history_aware_retriever`, nor the zero-hallucination fallback response is covered by automated tests.
- Files: `src/chain.py` (lines 92–226), `tests/test_sanity.py` (lines 68–107)
- Risk: Prompt template variable mismatches, `langchain_classic` upgrade breaks, or FlashRank metadata regressions can ship unnoticed.
- Priority: High

**Populated MCP Tool Execution (`src/mcp_server.py`):**
- What's not tested: `tests/test_sanity.py` only invokes `list_indexed_documents()` on an unpopulated/default state; `search_documents()` (with hybrid, dense-only, and reranker flags, `relevance_score` formatting, and error cases) and `list_indexed_documents()` against a populated ChromaDB store have zero automated test coverage.
- Files: `src/mcp_server.py` (lines 42–158), `tests/test_sanity.py` (lines 58–65)
- Risk: MCP tool schema or response formatting regressions break external Cursor / Claude Desktop clients silently.
- Priority: Medium

**Streamlit Application Logic & State Transitions (`app.py`):**
- What's not tested: All 593 lines of `app.py`—including multi-PDF upload handling, `chain_config` rebuild triggers, `429`/`503` LLM fallback state sync, `render_source_chunks` HTML rendering, and session reset—have zero automated tests.
- Files: `app.py` (lines 132–593)
- Risk: UI state desyncs (such as the fallback LLM mismatch) and HTML rendering bugs persist across releases.
- Priority: Medium

---

*Concerns audit: 2026-12-06*
