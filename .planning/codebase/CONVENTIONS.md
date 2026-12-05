---
last_mapped_commit: b2eae65f7ce1cf53700237ab5984dd028091efbd
last_mapped_at: 2026-12-06
---
# Coding Conventions

**Analysis Date:** 2026-12-06

## Naming Patterns

**Files:**
- Use `snake_case.py` for all Python modules, entrypoints, and test/diagnostic scripts: `src/config.py`, `src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`, `tests/test_sanity.py`, `tests/check_gemini_quota.py`.
- Keep the Streamlit entrypoint at repository root as `app.py`.

**Functions:**
- Use `snake_case` for all functions: `load_pdf`, `chunk_documents`, `build_hybrid_retriever`, `render_source_chunks`.
- Prefix internal/private module helper functions with a single leading underscore `_`: `_clear_collection_entries` (`src/ingestion.py`), `_ensure_active_api_key` (`src/mcp_server.py`), `_format_rate_error` (`tests/check_gemini_quota.py`).
- Prefix test functions with `test_` (`test_chunking_and_metadata`, `test_prompts`, `test_imports`, `test_mcp_server`, `test_hybrid_retriever_rrf` in `tests/test_sanity.py`).

**Variables:**
- Use `snake_case` for local variables and function parameters (`active_api_key`, `persist_directory`, `retrieved_docs`, `dense_weight`).
- Use `UPPER_SNAKE_CASE` for module-level configuration constants, paths, and prompt templates (`BASE_DIR`, `CHROMA_DIR`, `DEFAULT_LLM_MODEL`, `DEFAULT_CHUNK_SIZE`, `CONTEXTUALIZE_Q_PROMPT`, `QA_SYSTEM_PROMPT`).
- Prefix private module-level constants or intermediate setup variables with `_` (`_LEGACY_LLM_ALIASES`, `_LEGACY_EMBEDDING_ALIASES`, `_raw_llm`, `_raw_embed` in `src/config.py`).

**Types & Classes:**
- Use `PascalCase` for class names; prefix internal wrapper or test stub classes with `_` (`_ResilientGoogleEmbeddings` in `src/ingestion.py`, `_MockVectorStore` in `tests/test_sanity.py`).
- Use explicit Python type annotations on function signatures across `src/` (`List[Document]`, `Optional[str]`, `Set[str]`, `BaseRetriever`, `Chroma`, `str | Path`), as mandated in `AGENTS.md`:
  ```python
  def chunk_documents(
      documents: List[Document],
      chunk_size: int = DEFAULT_CHUNK_SIZE,
      chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
  ) -> List[Document]:
  ```
- Note mixed style in `app.py`: UI helpers use built-in `list` (`def render_source_chunks(retrieved_docs: list) -> None:`), while `src/` uses `typing.List`, `typing.Optional`, `typing.Set`, and PEP 604 `str | Path`.

## Code Style

**Formatting:**
- Tool: Not detected (no `.prettierrc`, `pyproject.toml`, `ruff.toml`, or `black` config in repository; `AGENTS.md` mandates PEP 8 compliance).
- Indentation: 4 spaces.
- Quotes: Double quotes `"..."` for strings and docstrings; multi-line SQL/CSS/prompt blocks use triple double quotes `"""..."""`.
- Trailing commas: Used consistently in multi-line function calls, lists, and dictionaries.
- Visual section dividers: Major logical sections in `src/chain.py` and `app.py` use `# ==============================================================================` banner blocks.

**Linting:**
- Tool: Not detected (no `ruff`, `flake8`, `pylint`, or `mypy` configuration files or dependencies in `requirements.txt`).
- One inline `# noqa: E402` suppression is present in `tests/check_gemini_quota.py` on imports placed after `sys.path.insert(...)`.

## Import Organization

**Order:**
1. Standard library imports (`os`, `sys`, `time`, `shutil`, `tempfile`, `argparse`, `re`, `pathlib.Path`, `typing`)
2. Third-party library imports (`streamlit`, `dotenv`, `langchain_*`, `google.genai`, `mcp`)
3. Absolute intra-package imports (`from src.config import ...`, `from src.ingestion import ...`, `from src.chain import ...`)

**Path Aliases & Path Bootstrapping:**
- No path aliases configured; all project imports use absolute `src.<module>` paths.
- Directly executable scripts outside `app.py` (`src/mcp_server.py`, `tests/test_sanity.py`, `tests/check_gemini_quota.py`) prepend the repository root to `sys.path` before importing `src.*`:
  ```python
  PROJECT_ROOT = Path(__file__).resolve().parent.parent
  if str(PROJECT_ROOT) not in sys.path:
      sys.path.insert(0, str(PROJECT_ROOT))
  ```

**Compatibility Import Fallbacks:**
- Wrap third-party package layout changes in `try ... except (ImportError, ModuleNotFoundError):` blocks rather than failing on older/newer installs (e.g., `langchain` vs `langchain_classic` in `src/chain.py`, `mcp.server.fastmcp` vs `mcp.server.mcpserver` in `src/mcp_server.py`).

## Architectural & AGENTS.md Rules

`AGENTS.md` establishes strict module boundaries that new code must preserve:
- **`src/config.py`**: Single source of truth for paths (`BASE_DIR`, `DATA_DIR`, `CHROMA_DIR`, `UPLOADS_DIR`), model defaults (`DEFAULT_LLM_MODEL`, `DEFAULT_EMBEDDING_MODEL`, `DEFAULT_TEMPERATURE = 0.0`), and chunking/retrieval hyperparameters. Do NOT hardcode file paths or API keys elsewhere.
- **`src/ingestion.py`**: Normalize PDF page numbers to 1-indexed (`page_num + 1`) and preserve `source`, `file_name`, `page`, `chunk_index`, and `total_chunks` in `Document.metadata`.
- **`src/chain.py`**: Keep `DEFAULT_TEMPERATURE = 0.0`, preserve anti-hallucination prompt rules (including exact fallback `"I cannot find this information in the uploaded document(s)."`), and always return both `"answer"` and inspectable `"context"` documents.
- **`src/mcp_server.py`**: Validate API keys via `src.config.is_api_key_configured()` and handle missing keys or empty `CHROMA_DIR` gracefully by returning descriptive strings rather than raising unhandled exceptions.
- **`app.py`**: Presentation and session state only; delegate PDF parsing, vectorstore operations, and chain construction to `src/ingestion.py` and `src/chain.py`.
- **Secrets & Git hygiene**: Never read, log, or commit `.env`, `.env.local`, `.env.*.local`, `.streamlit/secrets.toml`, or `data/chroma_db/`. Always check `is_api_key_configured()` or `get_active_api_key()` from `src/config.py`.

## Error Handling

**Patterns:**
- **Precondition validation:** Raise `FileNotFoundError` for missing input files (`load_pdf` in `src/ingestion.py`) and `ValueError` for missing API keys (`get_embeddings` in `src/ingestion.py`, `get_llm` in `src/chain.py`, `_ensure_active_api_key` in `src/mcp_server.py`).
- **API rate-limit & transient error resilience:** Inspect exception message strings for status/quota tokens (`"429"`, `"500"`, `"503"`, `"RESOURCE_EXHAUSTED"`, `"INTERNAL"`, `"UNAVAILABLE"`, `"PerDay"`, `"RequestsPerDay"`) to trigger exponential backoff (`_ResilientGoogleEmbeddings.embed_query` in `src/ingestion.py`), per-minute wait (`time.sleep(62)` in `create_or_update_vectorstore`), or fallback across `AVAILABLE_EMBEDDING_MODELS` (`src/ingestion.py`) and `AVAILABLE_LLM_MODELS` (`app.py`).
- **Windows file-lock fallback:** Wrap `shutil.rmtree` in `try ... except PermissionError:` and fall back to `chromadb.PersistentClient` collection deletion (`clear_vectorstore` and `_clear_collection_entries` in `src/ingestion.py`).
- **Boundary containment:** Catch `Exception` at UI (`app.py`) and MCP tool (`src/mcp_server.py`) boundaries, presenting clean `st.error(...)` messages or returning formatted error strings to MCP clients.

## Logging

**Framework:** Standard `print()` for CLI/test scripts and Streamlit status primitives for UI; Python's `logging` module is not used.

**Patterns:**
- Use `st.info`, `st.success`, `st.warning`, and `st.error` for user-facing runtime feedback in `app.py`.
- Use `print()` with structured step prefixes (`[1/4]`, `[OK]`, `[FAIL]`) in `tests/test_sanity.py` and `tests/check_gemini_quota.py`.
- Return human-readable status/diagnostic strings from `@mcp.tool()` functions in `src/mcp_server.py`.

## Comments

**When to Comment:**
- Explain *why* a design choice or workaround exists (e.g., 1-indexed page normalization in `load_pdf`, Windows SQLite lock workaround in `clear_vectorstore`, chunk size/overlap token rationale in `chunk_documents`).
- Mark pipeline stages with numbered comments (`# 1. Create history-aware retriever`, `# 2. Create document question-answering chain`).

**Docstrings:**
- Use module-level docstrings at the top of every `.py` file.
- Use Google-style docstrings (`Args:`, `Returns:`) on public functions across `src/` (`load_pdf`, `chunk_documents`, `create_or_update_vectorstore`, `get_all_documents_from_vectorstore`, `build_hybrid_retriever`, `build_rag_chain`, `search_documents`, `list_indexed_documents`).
- Use concise one-line docstrings on internal helpers and UI utilities (`_clear_collection_entries`, `_ensure_active_api_key`, `_format_rate_error`, `render_source_chunks`).

## Function Design

**Size:** Functions are generally focused and single-purpose (15–70 lines), except `create_or_update_vectorstore` in `src/ingestion.py` (~75 lines handling model fallback + batching + retry) and top-level imperative UI script flow in `app.py`.

**Parameters:**
- Default all model, chunking, and retrieval parameters to constants imported from `src/config.py` rather than literal values.
- Accept `api_key: Optional[str] = None` in backend factory functions (`get_embeddings`, `create_or_update_vectorstore`, `get_vectorstore`, `get_llm`, `build_rag_chain`) so callers can inject UI-provided keys or fall back to `get_active_api_key()`.

**Return Values:**
- Core functions return typed domain objects (`List[Document]`, `Chroma`, `BaseRetriever`, LangChain `Runnable`).
- `build_rag_chain` returns a LangChain `Runnable` producing `{"answer": str, "context": List[Document]}`; never strip `"context"`.
- MCP tools always return `str` payloads.

## Module Design

**Exports:**
- Modules expose functions and module-level constants directly; `__all__` is not used.

**Barrel Files:**
- `src/__init__.py` contains only a module docstring and `__version__ = "1.0.0"`. Do not add barrel re-exports; import directly from `src.config`, `src.ingestion`, `src.chain`, or `src.mcp_server`.

---

*Convention analysis: 2026-12-06*
