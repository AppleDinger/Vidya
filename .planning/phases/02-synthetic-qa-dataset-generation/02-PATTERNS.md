# Phase 2: Synthetic QA Dataset Generation - Pattern Map

**Mapped:** 2026-12-06
**Files analyzed:** 3 (2 new, 1 modified)
**Analogs found:** 3 / 3

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/config.py` (modify) | config | file-I/O | `src/config.py` (lines 12–21, 68–74) | exact |
| `src/eval_dataset.py` (new) | service + CLI | batch / transform | `src/ingestion.py` + `src/chain.py` + `tests/check_gemini_quota.py` | role-match |
| `tests/test_eval_dataset.py` (new) | test | batch / transform | `tests/test_sanity.py` | exact |

*(Note: Output artifacts under `data/eval_datasets/<stem>_qa.jsonl` and `data/eval_datasets/<stem>_qa.meta.json` are runtime data outputs defined in `02-RESEARCH.md` Pattern 1 rather than source modules; `src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`, and `app.py` remain untouched per D-04.)*

## Pattern Assignments

### `src/config.py` (config, file-I/O)

**Analog:** `src/config.py` (self-extension; lines 12–21, 68–85)

**Directory paths & auto-creation pattern** (`src/config.py` lines 12–21):
```python
# Base project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CHROMA_DIR = DATA_DIR / "chroma_db"
UPLOADS_DIR = DATA_DIR / "uploads"

# Ensure data directories exist
DATA_DIR.mkdir(exist_ok=True)
CHROMA_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)
```
Add `EVAL_DATASETS_DIR = DATA_DIR / "eval_datasets"` and `EVAL_DATASETS_DIR.mkdir(exist_ok=True)` in this exact block rather than hardcoding paths in `src/eval_dataset.py` (D-03).

**Phase hyperparameter grouping pattern** (`src/config.py` lines 68–74):
```python
# Retrieval & Hybrid Reranking Parameters (Phase 1 / v0.4.0)
DEFAULT_RETRIEVAL_K = 4
DEFAULT_HYBRID_CANDIDATES_K = 10
DEFAULT_RERANK_TOP_N = 4
DEFAULT_DENSE_WEIGHT = 0.5
DEFAULT_SPARSE_WEIGHT = 0.5
DEFAULT_RERANKER_MODEL = "ms-marco-MiniLM-L-12-v2"
```
Follow this `DEFAULT_*` `UPPER_SNAKE_CASE` constant naming and phase comment header for Phase 2 defaults (e.g., `DEFAULT_EVAL_NUM_SAMPLES`, `DEFAULT_EVAL_SEED`, `DEFAULT_EVAL_MIN_CHUNK_CHARS`, `DEFAULT_EVAL_REQUEST_DELAY_SECONDS`).

---

### `src/eval_dataset.py` (service + CLI, batch / transform)

**Analogs:**
- Ingestion reuse, API error retry/backoff, and model fallback: `src/ingestion.py` (lines 8–27, 31–101, 107–126, 200–248)
- Deterministic LLM setup and prompt banner style: `src/chain.py` (lines 11–46, 50–111)
- LLM quota fallback across `AVAILABLE_LLM_MODELS`: `app.py` (lines 514–555)
- CLI `sys.path` bootstrap, `is_api_key_configured()` guard, and `argparse` entrypoint: `src/mcp_server.py` (lines 13–16, 32–38) and `tests/check_gemini_quota.py` (lines 10–29, 54–58, 127–135)

**Imports & repo-root bootstrap pattern** (`src/mcp_server.py` lines 8–25 & `src/chain.py` lines 11–46):
```python
import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Sequence

# Ensure project root is on sys.path for direct script execution
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.documents import Document
from pydantic import BaseModel, Field

from src.config import (
    AVAILABLE_LLM_MODELS,
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_LLM_MODEL,
    DEFAULT_TEMPERATURE,
    EVAL_DATASETS_DIR,
    get_active_api_key,
    is_api_key_configured,
)
from src.ingestion import chunk_documents, load_pdf
from src.chain import get_llm
```
*(Follows CONVENTIONS.md order: stdlib -> third-party -> `from src.*`, keeping `sys.path` bootstrap before `src.*` imports so both `python -m src.eval_dataset` and `python src/eval_dataset.py` resolve cleanly.)*

**Auth / API key guard pattern** (`src/config.py` lines 82–85, `src/mcp_server.py` lines 32–38, `tests/check_gemini_quota.py` lines 56–58):
```python
def _ensure_active_api_key() -> None:
    """Verifies that a Gemini/Google API key is present for generating query embeddings."""
    if not is_api_key_configured():
        raise ValueError(
            "GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured. Please set GEMINI_API_KEY in your .env "
            "or environment variables before starting the MCP server."
        )
```
In CLI `__main__`, handle missing key gracefully with `print("ERROR: GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured in .env")` and `sys.exit(1)` (matching `tests/check_gemini_quota.py` lines 56–58).

**Core PDF loading & chunking reuse pattern** (`src/ingestion.py` lines 31–57, 60–101):
- Never re-implement `PyPDFLoader` or `RecursiveCharacterTextSplitter`.
- Call `load_pdf(pdf_path)` which raises `FileNotFoundError` if missing and stamps 1-indexed `doc.metadata["page"]`, `doc.metadata["file_name"]`, and `doc.metadata["source"]` (`path_obj.name`).
- Call `chunk_documents(pages, chunk_size=..., chunk_overlap=...)` which stamps 1-indexed `chunk.metadata["chunk_index"]` and `chunk.metadata["total_chunks"]`.

**Deterministic LLM instantiation pattern** (`src/chain.py` lines 92–111):
```python
def get_llm(
    model_name: str = DEFAULT_LLM_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
    api_key: Optional[str] = None,
) -> ChatGoogleGenerativeAI:
    active_api_key = api_key or get_active_api_key()
    if not active_api_key:
        raise ValueError("Gemini/Google API key must be provided or configured in .env")

    return ChatGoogleGenerativeAI(
        model=model_name,
        temperature=temperature,
        google_api_key=active_api_key,
    )
```
Reuse `get_llm(model_name=..., temperature=DEFAULT_TEMPERATURE, api_key=api_key)` and invoke `.with_structured_output(SchemaModel, method="json_schema")` (verified in `02-RESEARCH.md` against `langchain-google-genai==4.4.2`).

**Rate-limit retry, daily-quota detection & `AVAILABLE_LLM_MODELS` fallback pattern** (`src/ingestion.py` lines 118–126, 200–248 & `app.py` lines 516–555):
```python
# From src/ingestion.py lines 118-126 (exponential backoff on transient errors):
except Exception as exc:
    err_msg = str(exc)
    is_transient = any(
        token in err_msg for token in ("500", "429", "INTERNAL", "RESOURCE_EXHAUSTED")
    )
    if is_transient and attempt < 2:
        time.sleep(2 ** (attempt + 1))
    else:
        raise

# From src/ingestion.py lines 201-205 & 230-245 (candidate deduplication & PerDay fast fallback):
candidates = list(dict.fromkeys([primary_model, *AVAILABLE_LLM_MODELS]))
# ...
err_msg = str(exc)
is_daily_limit = "PerDay" in err_msg or "RequestsPerDay" in err_msg
is_rate_limit = "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg
if is_rate_limit and not is_daily_limit and attempt < 2:
    time.sleep(62)  # or min(65, 2 ** (attempt + 2)) / configurable backoff
```
Combine with `app.py` lines 519–520 token check `("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")` and `("500", "INTERNAL")` so daily limits immediately advance to the next model in `candidates` while transient `429`/`500`/`503` errors back off cleanly.

**CLI entrypoint pattern** (`tests/check_gemini_quota.py` lines 127–135):
```python
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="...")
    parser.add_argument(
        "--pdf",
        type=str,
        required=True,
        help="Path to source PDF document.",
    )
    # ...
    args = parser.parse_args()
```

---

### `tests/test_eval_dataset.py` (test, batch / transform)

**Analog:** `tests/test_sanity.py` (lines 1–123)

**Imports & path bootstrap pattern** (`tests/test_sanity.py` lines 6–15):
```python
import sys
from pathlib import Path
from langchain_core.documents import Document

# Ensure root directory is on PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import DEFAULT_CHUNK_SIZE, DEFAULT_CHUNK_OVERLAP
```

**Offline mock stub & fixture pattern** (`tests/test_sanity.py` lines 27–37, 74–107):
```python
sample_docs = [
    Document(
        page_content="ML-KEM-768 is a lattice-based post-quantum key encapsulation mechanism.",
        metadata={"source": "pqc.pdf", "file_name": "pqc.pdf", "page": 1, "chunk_index": 1, "total_chunks": 4},
    ),
    # ...
]

class _MockVectorStore:
    def as_retriever(self, **kwargs) -> BaseRetriever:
        return BM25Retriever.from_documents(sample_docs, k=2)
```
Mirror `_MockVectorStore` with an internal `_MockStructuredLLM` / `_MockLLM` stub returning deterministic Pydantic `BaseModel` items (or raising simulated `"429 RESOURCE_EXHAUSTED"` / `"PerDay"` exceptions on the first call to verify retry and `AVAILABLE_LLM_MODELS` fallback completely offline without `pytest` or live Gemini calls). Use `tempfile.TemporaryDirectory()` from stdlib for JSONL / `.meta.json` round-trip tests so Windows handles clean up reliably and nothing pollutes `data/eval_datasets/`.

**Standalone test runner pattern** (`tests/test_sanity.py` lines 110–123):
```python
if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Evaluation Dataset Tests")
    print("========================================")
    try:
        test_sampling_determinism()
        # ...
        print("\nAll evaluation dataset tests passed successfully!")
    except Exception as e:
        print(f"\nEvaluation dataset test failed: {e}")
        sys.exit(1)
```
*(Note: Keep individual `test_*` functions top-level with `assert` statements so they execute both via `.\venv\Scripts\python.exe tests\test_eval_dataset.py` and with `pytest` if installed later in Phase 3/4.)*

## Shared Patterns

### API Key Gate & Secret Hygiene
**Source:** `src/config.py` (lines 77–85), `src/mcp_server.py` (lines 32–38), `src/chain.py` (lines 103–105)
**Apply to:** `src/eval_dataset.py`, `tests/test_eval_dataset.py`
```python
def is_api_key_configured() -> bool:
    """Check if a valid Gemini/Google API key is present in environment or config."""
    key = get_active_api_key()
    return bool(key and not key.startswith("your_"))
```
- Always validate `is_api_key_configured()` before invoking Gemini when no explicit mock/injected LLM or `api_key` is supplied.
- Never serialize `api_key` or `.env` values into `.meta.json`, JSONL records, or exception messages.

### Auditable 1-Indexed Document Lineage
**Source:** `src/ingestion.py` (lines 51–55, 97–99)
**Apply to:** `src/eval_dataset.py`, `tests/test_eval_dataset.py`
```python
# src/ingestion.py lines 51-55:
for doc in raw_docs:
    page_num = doc.metadata.get("page", 0)
    doc.metadata["page"] = page_num + 1  # 1-indexed for human readability
    doc.metadata["file_name"] = path_obj.name
    doc.metadata["source"] = path_obj.name

# src/ingestion.py lines 97-99:
for idx, chunk in enumerate(chunks):
    chunk.metadata["chunk_index"] = idx + 1
    chunk.metadata["total_chunks"] = len(chunks)
```
- Copy `source`, `file_name`, 1-indexed `page` / `pages`, `chunk_index` / `chunk_indices`, and verbatim `reference_contexts` directly from `Document.page_content` and `Document.metadata`; never let the LLM rewrite contexts or page numbers.

### Gemini Free Tier Rate-Limit Resilience
**Source:** `src/ingestion.py` (lines 118–126, 200–248), `app.py` (lines 516–555)
**Apply to:** `src/eval_dataset.py`
- Detect transient errors via token checks `("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "500", "INTERNAL")`.
- Distinguish daily quota exhaustion (`"PerDay" in err_msg or "RequestsPerDay" in err_msg`) from per-minute limits so daily limits immediately rotate across `list(dict.fromkeys([primary_model, *AVAILABLE_LLM_MODELS]))` instead of sleeping unnecessarily.

### Windows-Safe Path Handling & Module Boundaries
**Source:** `src/config.py` (lines 13–21), `src/ingestion.py` (lines 41–43)
**Apply to:** `src/config.py`, `src/eval_dataset.py`, `tests/test_eval_dataset.py`
- Construct paths using `pathlib.Path` (`DATA_DIR / "eval_datasets"`), normalize POSIX strings (`.as_posix()`) when recording relative paths in JSON manifests, and keep `src/eval_dataset.py` decoupled from `app.py` and `src/mcp_server.py`.

## No Analog Found

No files lack a codebase analog. For the two *new capabilities* inside `src/eval_dataset.py` without direct prior equivalents in `src/` — (1) `ChatGoogleGenerativeAI.with_structured_output(PydanticModel, method="json_schema")` and (2) RAGAS `SingleTurnSample`-compatible JSONL + `.meta.json` serialization — use the verified patterns documented in `02-RESEARCH.md` (lines 160–173, 261–299).

## Metadata

**Analog search scope:** `src/` (`config.py`, `ingestion.py`, `chain.py`, `mcp_server.py`), `app.py`, `tests/` (`test_sanity.py`, `check_gemini_quota.py`), `.planning/codebase/` (`CONVENTIONS.md`, `ARCHITECTURE.md`)
**Files scanned:** 9
**Pattern extraction date:** 2026-12-06
