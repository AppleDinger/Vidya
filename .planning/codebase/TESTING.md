---
last_mapped_commit: b2eae65f7ce1cf53700237ab5984dd028091efbd
last_mapped_at: 2026-12-06
---
# Testing Patterns

**Analysis Date:** 2026-12-06

## Test Framework

**Runner:**
- No external test framework (`pytest`, `unittest`) is configured or listed in `requirements.txt` (Python `3.13.15` environment).
- Note: `.gitignore` ignores `.pytest_cache/`, though `pytest` is not installed in `venv/`.
- Tests are written as standalone executable Python scripts using built-in `assert` statements and a `__main__` runner block (`tests/test_sanity.py`).

**Config:**
- Not detected (no `pytest.ini`, `pyproject.toml`, `setup.cfg`, or `tox.ini`).

**Assertion Library:**
- Built-in Python `assert` statements with descriptive failure messages.

**Run Commands:**
```bash
python tests/test_sanity.py                 # Run offline sanity & unit verification tests
python tests/check_gemini_quota.py          # Probe configured Gemini LLM & embedding quotas (requires .env key)
python tests/check_gemini_quota.py --all-models  # List all API models and token limits
```
- Note: `AGENTS.md` Section 3 lists `python test_sanity.py`, while the actual test file path in the repository is `tests/test_sanity.py`.

## Test File Organization

**Location:**
- Separate `tests/` directory at the repository root.

**Naming:**
- Test verification scripts use `test_*.py` (`tests/test_sanity.py`).
- Live API diagnostic/probe utilities live alongside tests as descriptive scripts (`tests/check_gemini_quota.py`).

**Structure:**
```text
tests/
├── test_sanity.py           # Offline unit & integration sanity checks (no live API calls required)
└── check_gemini_quota.py    # Live Google GenAI quota, token limit, and connectivity diagnostic CLI
```

## Test Structure

**Suite Organization:**
Tests in `tests/test_sanity.py` are plain `test_*()` functions executed sequentially from `if __name__ == "__main__":`, printing step progress and exiting non-zero on failure:
```python
def test_chunking_and_metadata():
    print("[1/4] Testing chunking and metadata preservation...")
    sample_text = (
        "Retrieval-Augmented Generation (RAG) is an AI architecture that enhances "
        "Large Language Models by grounding them on external knowledge bases.\n\n"
        "Vidya uses Google Gemini's text-embedding-004 and ChromaDB for vector retrieval. "
        "Each chunk maintains strict page lineage and metadata to guarantee that every "
        "synthesized fact can be cross-examined against original PDF sources."
    )
    mock_doc = Document(
        page_content=sample_text,
        metadata={"source": "test_spec.pdf", "page": 1, "file_name": "test_spec.pdf"},
    )

    chunks = chunk_documents([mock_doc], chunk_size=150, chunk_overlap=30)
    assert len(chunks) > 0, "No chunks generated!"
    assert chunks[0].metadata["page"] == 1, "Page metadata lost during chunking!"
    assert chunks[0].metadata["file_name"] == "test_spec.pdf", "Filename lost!"
    assert "chunk_index" in chunks[0].metadata, "chunk_index missing in chunk metadata!"
    print(f"      Successfully generated {len(chunks)} chunks with verified metadata.")


if __name__ == "__main__":
    try:
        test_imports()
        test_chunking_and_metadata()
        test_prompts()
        test_mcp_server()
        test_hybrid_retriever_rrf()
        print("\nAll sanity checks passed successfully!")
    except Exception as e:
        print(f"\nSanity check failed: {e}")
        sys.exit(1)
```

**Patterns:**
- **Path setup:** Prepend repository root via `sys.path.insert(0, str(Path(__file__).resolve().parent.parent))` at module top so `from src.*` imports resolve when run from any working directory.
- **Setup:** Construct inline `langchain_core.documents.Document` objects inside each test function; no shared setup/teardown hooks or `conftest.py`.
- **Assertions:** Assert structural invariants (`len(chunks) > 0`, required metadata keys, prompt guardrail substrings like `"I cannot find this information"`, exact server name `mcp.name == "Vidya-Document-Intelligence"`, return types, and top-ranked lexical match).

## Mocking

**Framework:** None (`unittest.mock` is not used). Inline duck-typed stub classes are defined inside test functions.

**Patterns:**
```python
    class _MockVectorStore:
        def as_retriever(self, **kwargs) -> BaseRetriever:
            return BM25Retriever.from_documents(sample_docs, k=2)

    hybrid = build_hybrid_retriever(
        vectorstore=_MockVectorStore(),
        retrieval_k=2,
        use_hybrid=True,
        use_reranker=False,
        documents=sample_docs,
    )
    results = hybrid.invoke("ML-KEM-768 post-quantum")
```
(From `test_hybrid_retriever_rrf` in `tests/test_sanity.py`.)

**What to Mock:**
- External embedding/vectorstore calls (`vectorstore.as_retriever`) when testing retriever assembly and RRF fusion offline (`_MockVectorStore` in `tests/test_sanity.py`).
- Pass pre-loaded `documents=sample_docs` to `build_hybrid_retriever` to bypass ChromaDB reads during offline unit tests.

**What NOT to Mock:**
- Pure LangChain text splitting (`chunk_documents` in `src/ingestion.py`), prompt templates (`QA_PROMPT`, `CONTEXTUALIZE_Q_PROMPT` in `src/chain.py`), and FastMCP server metadata registration (`src/mcp_server.py`).

## Fixtures and Factories

**Test Data:**
Synthetic `Document` objects are constructed inline inside each test function:
```python
    sample_docs = [
        Document(
            page_content="ML-KEM-768 is a lattice-based post-quantum key encapsulation mechanism.",
            metadata={"source": "pqc.pdf", "page": 1, "chunk_index": 1, "total_chunks": 4},
        ),
        Document(
            page_content="Traditional ECDHE relies on elliptic-curve discrete logarithm hardness.",
            metadata={"source": "pqc.pdf", "page": 2, "chunk_index": 2, "total_chunks": 4},
        ),
    ]
```

**Location:**
- Inline within `tests/test_sanity.py`. A sample PDF exists at `assets/Partially_Hybrid_PQC_Auth.pdf` for manual/end-to-end UI testing, though it is not loaded automatically by `tests/test_sanity.py`.

## Coverage

**Requirements:** None enforced (no `coverage` or `pytest-cov` dependency or threshold configured).

**View Coverage:**
```bash
Not configured
```

## Test Types

**Unit Tests:**
- Covered in `tests/test_sanity.py`:
  - `test_imports`: Verifies core `src.*` modules and `langchain_google_genai` import cleanly.
  - `test_chunking_and_metadata`: Tests `chunk_documents` splitting and preservation of `page`, `file_name`, and `chunk_index` metadata.
  - `test_prompts`: Verifies anti-hallucination guardrails in `QA_PROMPT` and standalone reformulation wording in `CONTEXTUALIZE_Q_PROMPT`.
  - `test_mcp_server`: Verifies `FastMCP` instance name and graceful string return from `list_indexed_documents()`.
  - `test_hybrid_retriever_rrf`: Verifies `BM25Retriever` + `EnsembleRetriever` RRF ranking via `_MockVectorStore` (with `use_reranker=False`).

**Integration / Diagnostic Tests:**
- `tests/check_gemini_quota.py`: Live integration diagnostic against `google.genai.Client` that validates `GEMINI_API_KEY` / `GOOGLE_API_KEY`, inspects model token limits, runs a 1-token `generate_content` probe across `AVAILABLE_LLM_MODELS`, checks embedding vector dimensions across `AVAILABLE_EMBEDDING_MODELS`, and verifies `count_tokens`.
- Automated tests do not cover `load_pdf`, `create_or_update_vectorstore`, `get_vectorstore`, `clear_vectorstore`, `FlashrankRerank` (`use_reranker=True`), `build_rag_chain`, `search_documents`, or `app.py`.

**E2E Tests:**
- Not used (Streamlit UI in `app.py` is verified manually).

## Common Patterns

**Async Testing:**
- Not applicable; all core modules (`src/*.py`), Streamlit callbacks (`app.py`), MCP tools (`src/mcp_server.py`), and tests (`tests/test_sanity.py`) execute synchronously.

**Error Testing:**
- Tested indirectly via graceful-degradation assertions rather than exception assertions: `test_mcp_server()` in `tests/test_sanity.py` invokes `list_indexed_documents()` against an unpopulated or unconfigured state and asserts `isinstance(empty_result, str)`.
- Live error parsing (`429`, `404`, `503`) is exercised in `_format_rate_error` inside `tests/check_gemini_quota.py`.

---

*Testing analysis: 2026-12-06*
