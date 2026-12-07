# Phase 03: Automated Scoring Suite - Pattern Map

**Mapped:** 2026-12-07
**Files analyzed:** 5
**Analogs found:** 5 / 5

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/eval_scoring.py` | service / CLI | batch / transform | `src/eval_dataset.py` | exact |
| `src/config.py` | config | configuration | `src/config.py` (lines 12-24, 78-85) | exact |
| `tests/test_eval_scoring.py` | test | offline unit / mocked integration | `tests/test_eval_dataset.py` | exact |
| `requirements.txt` | config | dependency manifest | `requirements.txt` | exact |
| `.gitignore` | config | ignore rules | `.gitignore` | exact |

*(Note: `data/eval_results/<stem>_eval_report.json` and `data/eval_results/<stem>_eval_summary.md` are generated runtime outputs produced by `src/eval_scoring.py` using the atomic persistence pattern.)*

## Pattern Assignments

### `src/eval_scoring.py` (service / CLI, batch / transform)

**Analog:** `src/eval_dataset.py`

**Imports & `PROJECT_ROOT` sys.path pattern** (`src/eval_dataset.py` lines 9-46):
```python
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Any, Callable, Dict, List, Literal, Optional, Sequence

# Ensure project root is on sys.path for direct script execution
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.documents import Document
from pydantic import BaseModel, Field

from src.chain import get_llm
from src.config import (
    AVAILABLE_LLM_MODELS,
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_EVAL_MAX_RETRIES,
    DEFAULT_EVAL_REQUEST_DELAY_SECONDS,
    DEFAULT_EVAL_SCHEMA_VERSION,
    DEFAULT_LLM_MODEL,
    DEFAULT_TEMPERATURE,
    is_api_key_configured,
)
from src.ingestion import chunk_documents, load_pdf
```

**Pydantic Schema pattern** (`src/eval_dataset.py` lines 75-91):
```python
class QASampleRecord(BaseModel):
    """Persisted JSONL evaluation record combining RAGAS fields with auditable PDF lineage."""

    sample_id: str
    user_input: str
    reference: str
    reference_contexts: List[str]
    question_type: str
    source: str
    file_name: str
    page: int
    pages: List[int]
    chunk_index: int
    chunk_indices: List[int]
    generation_model: str
    seed: int
```
Copy this typed `BaseModel` style for `RetrievedChunkLineage`, `SampleScoreRecord`, `MetricAggregateStats`, `ModeComparisonSummary`, and `EvalReport`.

**API Key Pre-Flight Gate** (`src/eval_dataset.py` lines 93-107):
```python
def _ensure_active_api_key(api_key: Optional[str] = None) -> None:
    if not (api_key and api_key.strip()) and not is_api_key_configured():
        raise ValueError(
            "GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured. Please set GEMINI_API_KEY "
            "in your .env or environment variables before generating synthetic QA datasets."
        )
```

**Dataset Loading & RAGAS Projection Reuse** (`src/eval_dataset.py` lines 712-759):
Import `QASampleRecord`, `load_qa_dataset`, `to_ragas_records`, and `_atomic_write_text` (or expose a public alias / reuse directly) from `src.eval_dataset`.

**CLI `main(argv)` & Exit Code pattern** (`src/eval_dataset.py` lines 762-864):
```python
def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="..."
    )
    parser.add_argument("--pdf", type=str, required=True, help="...")
    # ...
    args = parser.parse_args(argv)
    try:
        # run pipeline + save artifacts
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1

if __name__ == "__main__":
    sys.exit(main())
```

---

### `src/config.py` (config, configuration)

**Analog:** `src/config.py` (self-analog — extend existing sections)

**Directory Path & `mkdir(exist_ok=True)` pattern** (`src/config.py` lines 13-23):
```python
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CHROMA_DIR = DATA_DIR / "chroma_db"
UPLOADS_DIR = DATA_DIR / "uploads"
EVAL_DATASETS_DIR = DATA_DIR / "eval_datasets"

# Ensure data directories exist
DATA_DIR.mkdir(exist_ok=True)
CHROMA_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)
EVAL_DATASETS_DIR.mkdir(exist_ok=True)
```
Add `EVAL_RESULTS_DIR = DATA_DIR / "eval_results"` (with `EVAL_RESULTS_DIR.mkdir(exist_ok=True)`) and `EVAL_CHROMA_DIR = DATA_DIR / "eval_chroma_db"` (created on demand or via `mkdir(exist_ok=True)`).

**Phase Constants Block pattern** (`src/config.py` lines 78-85):
```python
# Synthetic QA Dataset Generation Parameters (Phase 2 / v0.5.0)
DEFAULT_EVAL_NUM_SAMPLES = 12
DEFAULT_EVAL_SEED = 42
DEFAULT_EVAL_MIN_CHUNK_CHARS = 150
DEFAULT_EVAL_REQUEST_DELAY_SECONDS = 6.5
DEFAULT_EVAL_MAX_RETRIES = 3
DEFAULT_EVAL_SCHEMA_VERSION = "1.0"
```
Add a `# Automated RAGAS Scoring Suite Parameters (Phase 3 / v0.5.0)` block defining `DEFAULT_EVAL_MAX_WORKERS = 1`, `EVAL_RETRIEVAL_MODES`, and default dataset/timeout constants.

---

### `tests/test_eval_scoring.py` (test, offline unit / mocked integration)

**Analog:** `tests/test_eval_dataset.py`

**Imports & `PYTHONPATH` Setup** (`tests/test_eval_dataset.py` lines 10-31):
```python
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from langchain_core.documents import Document

# Ensure root directory is on PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import src.config as config
```

**Offline Stub Class pattern** (`tests/test_eval_dataset.py` lines 34-68):
Duck-typed classes (`_MockStructuredRunnable`, `_MockStructuredLLM`) injected via function parameters or `unittest.mock.patch.object(...)` so zero network/GenAI calls occur. Mirror this for `_MockRAGChain`, `_MockVectorStore`, and `_MockEvaluateResult` (returning `.scores = [{"faithfulness": ..., "answer_relevancy": ..., "context_recall": ..., "context_precision": ...}]`).

**Standalone `assert` + `__main__` Runner pattern** (`tests/test_eval_dataset.py` lines 116-147, 566-583):
```python
def test_config_eval_defaults():
    print("[1/8] Verifying Phase 2 config defaults and EVAL_DATASETS_DIR...")
    assert config.EVAL_DATASETS_DIR == config.DATA_DIR / "eval_datasets"
    # ...
    print("      Phase 2 config constants verified.")

if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Evaluation Dataset Tests")
    print("========================================")
    try:
        test_config_eval_defaults()
        # ...
        print("\nAll evaluation dataset tests passed successfully!")
    except Exception as exc:
        print(f"\nEvaluation dataset test failed: {exc}")
        sys.exit(1)
```

---

### `requirements.txt` (config, dependency manifest)

**Analog:** `requirements.txt` (lines 1-11)

```text
rank_bm25>=0.2.2
flashrank>=0.2.9
```
Append `ragas>=0.4.0,<0.5.0` using the same lower-bound/range style.

---

### `.gitignore` (config, ignore rules)

**Analog:** `.gitignore` (lines 19-23)

```gitignore
# Local Vector Storage & Processed Data
data/chroma_db/
data/uploads/
*.pdf
```
Add `data/eval_chroma_db/` directly under `data/chroma_db/`.

## Shared Patterns

### Free Tier Rate-Limit Retry & Model Fallback
**Source:** `src/eval_dataset.py` lines 47-54, 433-501
**Apply to:** `src/eval_scoring.py` (both RAG chain invocation and RAGAS `evaluate()` judge calls)
```python
_TRANSIENT_ERROR_TOKENS = (
    "429",
    "RESOURCE_EXHAUSTED",
    "503",
    "UNAVAILABLE",
    "500",
    "INTERNAL",
)
```
Iterate `list(dict.fromkeys([model_name, *AVAILABLE_LLM_MODELS]))`, check `"PerDay" in err_msg or "RequestsPerDay" in err_msg` to rotate models immediately, and apply bounded exponential backoff `min(62.0, float(2 ** (attempt + 2)))` with injectable `sleep_fn` for transient errors.

### Atomic UTF-8 File Persistence & Secret Hygiene
**Source:** `src/eval_dataset.py` lines 622-646, 677-680
**Apply to:** `src/eval_scoring.py` (JSON report, Markdown summary, and `.eval_index_meta.json` sidecar)
- Write via `tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target_path.parent, delete=False)` + `flush()` + `os.fsync()` + `os.replace(tmp_path, target_path)`.
- Strip any credential keys (`api_key`, `google_api_key`, `gemini_api_key`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`) and sanitize `NaN` floats to `None` (`json.dumps(..., allow_nan=False)`).

### Single-Turn RAG Inference & Chunk Lineage
**Source:** `src/chain.py` lines 169-226
**Apply to:** `src/eval_scoring.py` mode runner
- Call `build_rag_chain(vectorstore=..., retrieval_k=..., model_name=..., api_key=..., use_hybrid=..., use_reranker=...)`.
- Always invoke with `chain.invoke({"input": record.user_input, "chat_history": []})` and read `output["answer"]` and `output["context"]` (`List[Document]` with `page`, `chunk_index`, `file_name`, and optional `relevance_score`).

### Isolated ChromaDB Vectorstore Build/Reuse (Windows SQLite Safe)
**Source:** `src/ingestion.py` lines 173-280
**Apply to:** `src/eval_scoring.py` eval index helper
- Reuse `load_pdf()`, `chunk_documents()`, `get_vectorstore(persist_directory=chroma_dir)`, and `create_or_update_vectorstore(chunks, persist_directory=chroma_dir, replace_existing=True)` (which handles Windows SQLite `PermissionError` via `_clear_collection_entries()`).

## No Analog Found

| File / Component | Role | Data Flow | Reason |
|------------------|------|-----------|--------|
| RAGAS `evaluate()` + `LangchainLLMWrapper` / `LangchainEmbeddingsWrapper` integration inside `src/eval_scoring.py` | service | transform / judge | First RAGAS scoring integration in Vidya; use verified `ragas==0.4.4` code examples in `03-RESEARCH.md` (lines 227-261). |

## Metadata

**Analog search scope:** `src/`, `tests/`, `requirements.txt`, `.gitignore` (all verified git-tracked via `git ls-files`)
**Files scanned:** 7 (`src/config.py`, `src/eval_dataset.py`, `src/chain.py`, `src/ingestion.py`, `tests/test_eval_dataset.py`, `requirements.txt`, `.gitignore`)
**Pattern extraction date:** 2026-12-07
