# Phase 04: Regression Benchmarking - Pattern Map

**Mapped:** 2026-12-08
**Files analyzed:** 9
**Analogs found:** 8 / 9

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/config.py` | config | static-constants | `src/config.py` | exact (in-place modification) |
| `src/eval_benchmark.py` | service / CLI | file-I/O + transform | `src/eval_scoring.py` | exact |
| `tests/test_eval_benchmark.py` | test | unit + CLI integration | `tests/test_eval_scoring.py` | exact |
| `.github/workflows/eval_ci.yml` | config (CI/CD) | event-driven | — | none |
| `data/eval_results/Partially_Hybrid_PQC_Auth_benchmark_report.json` | data artifact | file-I/O | `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json` | exact |
| `data/eval_results/Partially_Hybrid_PQC_Auth_benchmark_summary.md` | docs artifact | file-I/O | `data/eval_results/Partially_Hybrid_PQC_Auth_eval_summary.md` | exact |
| `README.md` | documentation | static | `README.md` | exact (in-place modification) |
| `SRS.md` | documentation | static | `SRS.md` | exact (in-place modification) |
| `CHANGELOG.md` | documentation | static | `CHANGELOG.md` | exact (in-place modification) |

---

## Pattern Assignments

### `src/config.py` (config, static-constants) — In-Place Modification

**Analog:** `src/config.py` (self)

**Constants & section grouping pattern** (lines 89–100):
```python
# Automated RAGAS Scoring Suite Parameters (Phase 3 / v0.5.0)
DEFAULT_EVAL_DATASET_PATH = EVAL_DATASETS_DIR / "Partially_Hybrid_PQC_Auth_qa.jsonl"
DEFAULT_EVAL_MAX_WORKERS = 1
DEFAULT_EVAL_RAGAS_TIMEOUT = 180
DEFAULT_EVAL_RAGAS_MAX_RETRIES = 5
DEFAULT_EVAL_RAGAS_MAX_WAIT = 60
EVAL_RETRIEVAL_MODES = {
    "dense_only": {"use_hybrid": False, "use_reranker": False},
    "hybrid_rrf": {"use_hybrid": True, "use_reranker": False},
    "hybrid_reranked": {"use_hybrid": True, "use_reranker": True},
}
```
Append a `# Regression Benchmarking Parameters (Phase 4 / v0.5.0)` block immediately after `EVAL_RETRIEVAL_MODES` (line 99), defining `DEFAULT_EVAL_BASELINE_REPORT_PATH`, `DEFAULT_EVAL_BENCHMARK_REPORT_PATH`, `DEFAULT_EVAL_BENCHMARK_SUMMARY_PATH`, `DEFAULT_EVAL_THRESHOLDS`, `DEFAULT_EVAL_MAX_REGRESSION_DELTA`, and `DEFAULT_EVAL_MIN_VALID_RATIO`. Keep `DEFAULT_TEMPERATURE = 0.0` (line 65) and `is_api_key_configured()` (lines 107–110) untouched.

---

### `src/eval_benchmark.py` (service / CLI, file-I/O + transform)

**Analog:** `src/eval_scoring.py`

**Sys.path bootstrap & imports pattern** (lines 10–60 of `src/eval_scoring.py`):
```python
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Ensure project root is on sys.path for direct script execution
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import BaseModel, Field

from src.config import (
    DEFAULT_EVAL_DATASET_PATH,
    DEFAULT_LLM_MODEL,
    DEFAULT_RETRIEVAL_K,
    EVAL_CHROMA_DIR,
    EVAL_RESULTS_DIR,
    EVAL_RETRIEVAL_MODES,
    is_api_key_configured,
)
from src.eval_dataset import _atomic_write_text, _to_repo_posix_path
from src.eval_scoring import (
    EvalReport,
    METRIC_NAMES,
    MetricAggregateStats,
    ModeAggregateSummary,
    _redact_secrets,
    _sanitize_score,
    run_evaluation,
)
```
Note: `src/eval_benchmark.py` sits at the top of the evaluation DAG and MUST only import from `src.config`, `src.eval_dataset`, and `src.eval_scoring` (no UI/MCP/chain imports).

**Pydantic v2 report schema pattern** (lines 118–153 of `src/eval_scoring.py`):
```python
class MetricAggregateStats(BaseModel):
    """Summary statistics for a single RAGAS metric across evaluated samples."""

    mean: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    valid_count: int = 0
    failed_count: int = 0


class EvalReport(BaseModel):
    """Top-level evaluation report persisted to JSON and Markdown."""

    schema_version: str
    dataset_path: str
    source_pdf: str
    judge_model: str
    embedding_model: str
    retrieval_k: int
    modes_evaluated: List[str]
    generated_at: str
    summaries: Dict[str, ModeAggregateSummary]
```
Mirror this structure for `BenchmarkCheckRecord(BaseModel)` and `BenchmarkReport(BaseModel)` so `.model_dump()` serializes cleanly with `allow_nan=False`.

**Markdown rendering & atomic persistence pattern** (lines 562–593 and 654–679 of `src/eval_scoring.py`):
```python
def render_eval_markdown(report: EvalReport) -> str:
    """Renders a human-readable Markdown summary of the RAGAS evaluation report."""
    lines = [
        "# Vidya Automated RAGAS Evaluation Summary",
        "",
        f"- **Dataset:** `{report.dataset_path}`",
        ...
    ]
    ...
    return "\n".join(lines)


def save_eval_report(
    report: EvalReport,
    output_path: str | Path,
) -> Tuple[Path, Path]:
    """
    Atomically persists `EvalReport` as strict JSON (`allow_nan=False`) and sibling Markdown.
    """
    json_path = Path(output_path)
    if json_path.name.endswith("_eval_report.json"):
        md_name = json_path.name.replace("_eval_report.json", "_eval_summary.md")
    else:
        md_name = f"{json_path.stem}_summary.md"
    md_path = json_path.with_name(md_name)

    json_payload = json.dumps(
        report.model_dump(),
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    ) + "\n"
    md_payload = render_eval_markdown(report)

    _atomic_write_text(json_path, json_payload)
    _atomic_write_text(md_path, md_payload)
    return json_path, md_path
```
Adapt the sibling Markdown naming for `*_benchmark_report.json` -> `*_benchmark_summary.md` (with fallback `{stem}_summary.md`), and format the Markdown with a top-level `PASS`/`FAIL` verdict banner and 7-column comparison table (`Mode | Metric | Actual | Threshold | Baseline | Delta | Status`) per D-06.

**CLI entrypoint & error handling pattern** (lines 858–952 of `src/eval_scoring.py`):
```python
def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint for Vidya automated RAGAS scoring."""
    parser = argparse.ArgumentParser(
        description="Run automated RAGAS scoring across Vidya retrieval configurations."
    )
    ...
    args = parser.parse_args(argv)

    try:
        ...
        return 0
    except Exception as exc:
        print(f"ERROR: {_redact_secrets(str(exc))}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
```
Return `0` when all benchmark checks pass and `1` when any check fails, input validation fails, or an exception is raised (redacting any secrets via `_redact_secrets()`).

---

### `tests/test_eval_benchmark.py` (test, unit + CLI integration)

**Analog:** `tests/test_eval_scoring.py`

**Imports, sys.path bootstrap & offline test structure** (lines 1–26 of `tests/test_eval_scoring.py`):
```python
"""
Offline Unit & Tracer Verification Suite for Vidya Automated RAGAS Scoring.
...
"""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

# Ensure root directory is on PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import src.config as config
import src.eval_scoring as eval_scoring
```
Note: `pytest` is not in `requirements.txt` or `venv`; all tests use plain `assert` statements, `tempfile.TemporaryDirectory()`, and `unittest.mock.patch.object(...)` with zero network/API calls.

**Config verification test pattern** (lines 61–74 of `tests/test_eval_scoring.py`):
```python
def test_config_and_gitignore():
    print("[1/4] Verifying Phase 3 config constants and .gitignore...")
    assert config.EVAL_RESULTS_DIR == config.DATA_DIR / "eval_results"
    ...
```

**CLI & exit-code verification pattern** (lines 587–613 of `tests/test_eval_scoring.py`):
```python
            exit_code = eval_scoring.main([
                "--dataset", str(dataset_path),
                ...
            ])

        assert exit_code == 0
        assert output_json.exists()
        ...
        # Invalid arguments must return exit code 1 cleanly
        assert eval_scoring.main(["--dataset", str(dataset_path), "--modes", "not_a_mode"]) == 1
```

**`__main__` runner pattern** (lines 616–633 of `tests/test_eval_scoring.py`):
```python
if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Evaluation Scoring Tests")
    print("========================================")
    try:
        test_config_and_gitignore()
        ...
        print("\nAll evaluation scoring tests passed successfully!")
    except Exception as exc:
        print(f"\nEvaluation scoring test failed: {exc}")
        sys.exit(1)
```

---

### `data/eval_results/Partially_Hybrid_PQC_Auth_benchmark_report.json` & `Partially_Hybrid_PQC_Auth_benchmark_summary.md`

**Analogs:** `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json` and `data/eval_results/Partially_Hybrid_PQC_Auth_eval_summary.md`

Generated directly by running `src/eval_benchmark.py` against `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json` (self-baseline check, `delta = 0.0`, `allow_nan=False`, zero secrets). Both files are tracked in git under `data/eval_results/` per D-07.

---

### `README.md`, `SRS.md`, `CHANGELOG.md` (documentation, static) — In-Place Modifications

**Analogs:** Self (`README.md`, `SRS.md`, `CHANGELOG.md`)

- **`README.md`**: Add a new `## Evaluation & Regression Benchmarking` section (following the emoji-prefixed or clean `## ` heading style of lines 14–201) documenting threshold rules, CLI usage (`src/eval_benchmark.py`), and `.github/workflows/eval_ci.yml` CI/CD instructions (D-08).
- **`SRS.md`**: Update `Version Baseline` / `Last Synced` header (lines 4–6), add `src/eval_benchmark.py` to Section 2.1 Module Boundaries table (lines 27–35), mark `FR-11` as `Implemented`, and update Section 5 Milestone & Phase Summary table (`GEMINI.md` Section 2).
- **`CHANGELOG.md`**: Add a `### Phase 4: Regression Benchmarking — 2026-12-08` entry under `## [Unreleased] — v0.5.0 RAGAS Automated Evaluation Pipeline` (mirroring lines 11–28 in Keep a Changelog format).

---

## Shared Patterns

### Atomic UTF-8 File Persistence
**Source:** `src/eval_dataset.py` (lines 622–645)
**Apply to:** `src/eval_benchmark.py` (JSON & Markdown report writers)
```python
def _atomic_write_text(target_path: Path, content: str) -> None:
    """Atomically writes UTF-8 text via a temporary file in the target directory."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target_path.parent,
            prefix=f".{target_path.stem}_",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
```

### API Key Gating & Secret Redaction
**Source:** `src/config.py` (lines 102–110) and `src/eval_scoring.py` (lines 189–197)
**Apply to:** `src/eval_benchmark.py` (`--live` gate and CLI error output) and `.github/workflows/eval_ci.yml` (`workflow_dispatch` secret guard)
```python
# src/config.py:107-110
def is_api_key_configured() -> bool:
    """Check if a valid Gemini/Google API key is present in environment or config."""
    key = get_active_api_key()
    return bool(key and not key.startswith("your_"))

# src/eval_scoring.py:189-197
def _redact_secrets(text: str, extra_secrets: Sequence[str] = ()) -> str:
    """Strips API keys and credential patterns from diagnostic error messages."""
    cleaned = text
    for secret in extra_secrets:
        if secret and len(secret) >= 8:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned
```

### Strict `NaN`/`Inf` Guarding
**Source:** `src/eval_scoring.py` (lines 176–186)
**Apply to:** `src/eval_benchmark.py` (computed deltas, valid ratios, and `json.dumps(..., allow_nan=False)`)
```python
def _sanitize_score(value: Any) -> Optional[float]:
    """Converts NaN, infinite, or missing metric values to None for strict JSON safety."""
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(numeric) or math.isinf(numeric):
        return None
    return round(numeric, 6)
```

---

## No Analog Found

Files with no close match in the repository (planner should use `04-RESEARCH.md` patterns instead):

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `.github/workflows/eval_ci.yml` | config (CI/CD) | event-driven | No `.github/workflows/` files exist in the repository yet; use `04-RESEARCH.md` GitHub Actions pattern (`actions/checkout@v4`, `actions/setup-python@v5` with `cache: 'pip'`, `actions/upload-artifact@v4`, offline `push`/`pull_request` vs. secret-guarded `workflow_dispatch`). |

---

## Metadata

**Analog search scope:** `src/`, `tests/`, `.github/`, `data/eval_results/`, root documentation (`README.md`, `SRS.md`, `CHANGELOG.md`)
**Files scanned:** 16 tracked files via `git ls-files`
**Pattern extraction date:** 2026-12-08
