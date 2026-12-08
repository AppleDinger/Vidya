# Phase 04: Regression Benchmarking - Research

**Researched:** 2026-12-08
**Domain:** CI-integrated RAGAS regression benchmarking, threshold gating, and GitHub Actions automation
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Add a GitHub Actions workflow under `.github/workflows/` (e.g., `.github/workflows/eval_ci.yml`) to automate offline validation on `push` and `pull_request`.
- **D-02:** On every `push` and `pull_request` (without requiring `GEMINI_API_KEY`), run the full offline test suite (`tests/test_sanity.py`, `tests/test_eval_dataset.py`, `tests/test_eval_scoring.py`, and new Phase 4 benchmark tests) plus the benchmark CLI threshold check against the tracked baseline report `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json`.
- **D-03:** Trigger live Gemini RAGAS evaluation + threshold gating in GitHub Actions via manual `workflow_dispatch` only (with optional input overrides), preserving Free Tier Gemini quota while allowing maintainers to run live regression checks on demand when `secrets.GEMINI_API_KEY` is configured.
- **D-04:** Configure the GitHub Actions workflow with `pip` dependency caching, secret-presence guarding on the live `workflow_dispatch` job (never printing or committing secrets), and workflow artifact upload for generated benchmark JSON/Markdown reports.
- **D-05:** Persist both a machine-readable JSON benchmark report and a human-readable Markdown summary in `EVAL_RESULTS_DIR` (`data/eval_results/`) using atomic UTF-8 writes (`_atomic_write_text` / `os.replace`, `allow_nan=False`), mirroring `src/eval_scoring.py`.
- **D-06:** Format the Markdown benchmark summary with a top-level `PASS`/`FAIL` verdict banner followed by a per-mode comparison table showing `Mode`, `Metric`, `Actual`, `Threshold`, `Baseline`, `Delta`, and `Status` (`PASS`/`FAIL`), highlighting any failed or missing metrics.
- **D-07:** Track the validated PQC benchmark JSON and Markdown reports in git under `data/eval_results/` (free of secrets) as an auditable pre-`v0.6` reference baseline, while supporting `--output` for ad-hoc or CI runs.
- **D-08:** Document benchmark threshold rules, CLI usage, and CI/CD workflow instructions in a new `Evaluation & Regression Benchmarking` section of `README.md`, and synchronize `SRS.md` and `CHANGELOG.md` per `GEMINI.md`.
- **D-09:** Preserve Vidya's zero-hallucination mandate (`DEFAULT_TEMPERATURE = 0.0`), centralized `src/config.py` constants (for default thresholds, baseline paths, and benchmark output filenames), strict `src/` DAG boundaries, `is_api_key_configured()` gating, secret redaction in logs/reports, and standalone `tests/test_*.py` script-style offline tests using plain `assert` and `__main__` runners.

### the agent's Discretion
- Threshold policy details: exact default minimum RAGAS metric thresholds in `src/config.py` (calibrated against the Phase 3 PQC baseline in `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json`), whether thresholds support per-mode vs. primary-mode (`hybrid_reranked`) gating and optional JSON/CLI overrides, and relative-drop tolerance vs. absolute floors.
- Harness execution & failure handling: exact module/CLI design (e.g., `src/eval_benchmark.py`), supporting both offline validation of an existing `EvalReport` JSON and optional live `run_evaluation()` invocation, and how `null`/failed sample counts (e.g., transient quota errors) are gated.
- Exact GitHub Actions workflow filename, Python version matrix, and default benchmark output filenames under `data/eval_results/`.

### Deferred Ideas (OUT OF SCOPE)
- Cloud Deployment & Containerization (`v0.6`: `DEPLOY-01`, `DEPLOY-02`)
- Portfolio Demonstration Asset (`v0.7`: `PORT-01`, `PORT-02`)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| EVAL-05 | Regression benchmark harness enforces configurable minimum RAGAS metric thresholds to detect retrieval or grounding degradation across chunking, prompt, or model changes. | Centralized per-mode `DEFAULT_EVAL_THRESHOLDS` + `DEFAULT_EVAL_MAX_REGRESSION_DELTA` + `DEFAULT_EVAL_MIN_VALID_RATIO` in `src/config.py`; Pydantic `BenchmarkReport` and CLI/module `src/eval_benchmark.py` validating `EvalReport` JSON (or live `run_evaluation()`) with exit code `0`/`1` and atomic JSON/Markdown persistence. |
| EVAL-06 | CI-integrated test/benchmark workflow runs deterministic offline validation plus threshold checks and reports clear pass/fail exit codes. | `.github/workflows/eval_ci.yml` running `test_sanity.py`, `test_eval_dataset.py`, `test_eval_scoring.py`, `test_eval_benchmark.py`, and `src/eval_benchmark.py` baseline threshold check on `push`/`pull_request` without `GEMINI_API_KEY`, plus guarded `workflow_dispatch` live job and artifact uploads. |
</phase_requirements>

## Project Constraints (from GEMINI.md)

- **Zero Hallucination:** `temperature` must remain `0.0` (`DEFAULT_TEMPERATURE = 0.0` in `src/config.py:65`) for all RAG and evaluation synthesis calls; answers must cite `[Page X]` or emit the explicit insufficient-context fallback.
- **Module Boundaries:** Keep Streamlit UI in `app.py`, ingestion/vectorstore management in `src/ingestion.py`, retrieval/chain logic in `src/chain.py`, MCP tools in `src/mcp_server.py`, evaluation modules in `src/eval_*.py`, and centralized constants/paths in `src/config.py`.
- **Secrets & Data Hygiene:** Never commit `.env`, API keys (`AIza...`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`), `data/chroma_db/`, or `data/eval_chroma_db/`. Always gate GenAI/RAGAS calls with `is_api_key_configured()`, and redact credential patterns in persisted logs or reports.
- **Atomic & Strict Persistence:** Persist evaluation datasets and reports atomically (`_atomic_write_text`) in UTF-8 with `allow_nan=False`.
- **Mandatory GSD Phase Documentation Sync:** At the completion of Phase 04, update `CHANGELOG.md` (dated Phase 04 entry under `## [Unreleased]`) and `SRS.md` (Version Baseline, `FR-11` status to `Implemented`, Section 2.1 module table with `src/eval_benchmark.py`, Section 5 Milestone & Phase Summary table), and commit them together.

## Summary

Phase 04 builds the regression benchmarking and CI gating layer (`EVAL-05`, `EVAL-06`) directly on top of Phase 3's `EvalReport` schema (`src/eval_scoring.py`) and tracked baseline (`data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json`). No new external Python packages are required: `pydantic`, `ragas`, `python-dotenv`, and `pyyaml` are already present in `requirements.txt` / `venv`, and all new logic belongs in `src/config.py`, `src/eval_benchmark.py`, `tests/test_eval_benchmark.py`, `.github/workflows/eval_ci.yml`, and project documentation (`README.md`, `SRS.md`, `CHANGELOG.md`).

A critical empirical finding from inspecting the tracked Phase 3 baseline (`data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json:1618-1647`) is that `hybrid_reranked` contains `failed_count: 1` (`valid_count: 11` out of 12) for three metrics due to a transient Free Tier error, while `dense_only` and `hybrid_rrf` have `valid_count: 12, failed_count: 0`. Therefore, the threshold gate MUST NOT fail on `failed_count > 0` alone; instead, it should fail when `mean is None`, `valid_count == 0`, or `valid_count / (valid_count + failed_count) < min_valid_ratio` (e.g., `0.75`), ensuring the tracked baseline passes offline CI cleanly while catching total metric failures.

A second critical finding is that `.gitignore:23` excludes `*.pdf`, and `git ls-files assets/ data/` confirms `assets/Partially_Hybrid_PQC_Auth.pdf` is **not** tracked in git (while `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`, `.meta.json`, and `data/eval_results/Partially_Hybrid_PQC_Auth_eval_*` **are** tracked). Offline CI (`push`/`pull_request`) works completely without the PDF because it validates `tests/test_*.py` and runs `src/eval_benchmark.py` against the tracked JSON baseline. For the manual `workflow_dispatch` live job, the workflow must explicitly check for the PDF (or document that live CI runs require an accessible PDF path/input) rather than failing with an unexplained `FileNotFoundError`.

**Primary recommendation:** Implement `src/eval_benchmark.py` with per-mode thresholds calibrated against the Phase 3 PQC baseline, optional `--baseline` relative-drop checking, strict `allow_nan=False` atomic JSON/Markdown output, and `.github/workflows/eval_ci.yml` separating deterministic offline CI (`push`/`pull_request`) from secret-guarded live evaluation (`workflow_dispatch`).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Threshold constants & baseline paths | Config (`src/config.py`) | — | Single source of truth for `DEFAULT_EVAL_THRESHOLDS`, baseline report path, and output filenames (`GEMINI.md`, D-09). |
| Benchmark evaluation, comparison & gating | Evaluation (`src/eval_benchmark.py`) | `src/eval_scoring.py`, `src/eval_dataset.py` | Reuses `EvalReport`, `run_evaluation()`, `_redact_secrets()`, and `_atomic_write_text()` without polluting runtime RAG/UI/MCP modules. |
| Offline verification & workflow validation | Test Suite (`tests/test_eval_benchmark.py`) | Existing `tests/test_*.py` | Standalone `assert`-based script verifying threshold logic, exit codes, atomic writes, secret redaction, and CI YAML syntax offline. |
| Automated CI/CD execution & artifact upload | CI/CD (`.github/workflows/eval_ci.yml`) | GitHub Actions Secrets & Artifacts | Automates offline tests + baseline gate on `push`/`pull_request` and gates live Gemini runs behind `workflow_dispatch`. |
| Threshold & CI documentation | Docs (`README.md`, `SRS.md`, `CHANGELOG.md`) | — | Documents repeatable CLI/CI usage and satisfies `GEMINI.md` phase sync rules. |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.10–3.13 (local `3.13.15` [VERIFIED: `python --version`]) | Core runtime | Matches `README.md:69` and existing `venv`. |
| `pydantic` | v2 (via `langchain` / `ragas` [VERIFIED: `src/eval_scoring.py:25`]) | `BenchmarkCheckRecord` & `BenchmarkReport` schemas | Guarantees strict typing and `model_dump()` serialization matching `EvalReport`. |
| `ragas` | `>=0.4.0,<0.5.0` (`0.4.4` [VERIFIED: `requirements.txt:12`, `SRS.md:43`]) | Optional `--live` scoring via `run_evaluation()` | Already pinned in `requirements.txt`; no version change needed. |

### Supporting
| Tool / Action | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `actions/checkout` | `v4` [CITED: github.com/actions/checkout] | Check out repository in GitHub Actions | Every CI job. |
| `actions/setup-python` | `v5` [CITED: github.com/actions/setup-python] | Install Python + `cache: 'pip'` for `requirements.txt` | Every CI job to speed up `ragas`/`chromadb` installs. |
| `actions/upload-artifact` | `v4` [CITED: github.com/actions/upload-artifact] | Persist generated JSON/Markdown benchmark reports in CI | Upload CI benchmark outputs (`if: always()`). |
| `PyYAML` (`yaml`) | `6.0.3` [VERIFIED: `venv\Scripts\python.exe`] | Offline YAML syntax validation of `eval_ci.yml` in tests | Optional structural check inside `tests/test_eval_benchmark.py`. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Standalone `src/eval_benchmark.py` script + `assert` tests | `pytest` + `pytest-cov` | `pytest` is not in `requirements.txt` or `venv` [VERIFIED: `.planning/codebase/TESTING.md:12-13`]; standalone scripts match all 3 existing test suites and D-09. |
| Per-mode thresholds (`dense_only`, `hybrid_rrf`, `hybrid_reranked`) | Single flat threshold across all modes | `dense_only` `context_precision` is `0.6181` vs `hybrid_reranked` `0.7955` [VERIFIED: `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json:42,1641`]; a flat `0.70` threshold would fail `dense_only` on the tracked baseline. |

**Installation:**
No new packages need to be added to `requirements.txt`. Existing dependencies install via:
```bash
pip install -r requirements.txt
```

## Package Legitimacy Audit

No new external PyPI, npm, or crates packages are introduced in Phase 04. All implementation relies on Python 3.13 standard library modules (`argparse`, `json`, `os`, `pathlib`, `sys`, `datetime`) and existing verified dependencies in `requirements.txt`.

## Architecture Patterns

### System Architecture Diagram

```mermaid
flowchart TD
    subgraph Inputs["1. Benchmark Inputs"]
        ReportJSON["EvalReport JSON\n(Tracked Baseline or Candidate)"]
        LiveCLI["--live Flag\n(run_evaluation via Gemini)"]
        Config["src/config.py\n(DEFAULT_EVAL_THRESHOLDS + CLI Overrides)"]
    end

    subgraph Harness["2. Regression Harness (src/eval_benchmark.py)"]
        LiveCLI -->|"is_api_key_configured()"| ReportJSON
        ReportJSON --> Loader["Load & Validate EvalReport (Pydantic)"]
        Config --> Gate["Threshold & Regression Evaluator\n(Floor + Delta + Min Valid Ratio)"]
        Loader --> Gate
    end

    subgraph Outputs["3. Atomic Outputs & CI Gate"]
        Gate -->|"allow_nan=False"| JSONOut["*_benchmark_report.json"]
        Gate -->|"PASS/FAIL Banner + Table"| MDOut["*_benchmark_summary.md"]
        Gate -->|"All Passed"| Exit0["Exit Code 0 (CI Green)"]
        Gate -->|"Any Failed / Missing"| Exit1["Exit Code 1 (CI Blocked)"]
    end
```

### Recommended Project Structure
```text
Vidya/
├── .github/
│   └── workflows/
│       └── eval_ci.yml                      # Offline CI (push/PR) + manual live workflow_dispatch
├── data/
│   └── eval_results/
│       ├── Partially_Hybrid_PQC_Auth_eval_report.json      # Tracked Phase 3 baseline
│       ├── Partially_Hybrid_PQC_Auth_eval_summary.md       # Tracked Phase 3 summary
│       ├── Partially_Hybrid_PQC_Auth_benchmark_report.json # Tracked Phase 4 benchmark baseline
│       └── Partially_Hybrid_PQC_Auth_benchmark_summary.md  # Tracked Phase 4 benchmark summary
├── src/
│   ├── config.py                            # Centralized thresholds, baseline & output paths
│   ├── eval_dataset.py                      # Reused _atomic_write_text(), _to_repo_posix_path()
│   ├── eval_scoring.py                      # Reused EvalReport, METRIC_NAMES, run_evaluation(), _redact_secrets()
│   └── eval_benchmark.py                    # New regression benchmark harness & CLI
└── tests/
    └── test_eval_benchmark.py               # Offline unit & CLI integration tests
```

### Pattern 1: Calibrated Per-Mode Thresholds & Relative Regression Gating
**What:** Define `DEFAULT_EVAL_THRESHOLDS` in `src/config.py` keyed by retrieval mode (`dense_only`, `hybrid_rrf`, `hybrid_reranked`, plus `"default"` fallback), paired with `DEFAULT_EVAL_MAX_REGRESSION_DELTA = 0.05` and `DEFAULT_EVAL_MIN_VALID_RATIO = 0.75`.
**When to use:** Always when evaluating `EvalReport` summaries so mode-specific retrieval expectations are enforced without falsely failing `dense_only` or transient single-sample Free Tier skips (`11/12 = 0.9167 >= 0.75`).

Verified Phase 3 baseline means from `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json`:
- `dense_only` (`valid_count=12, failed_count=0` for all 4 metrics, lines 19–48):
  - `faithfulness`: `0.916667` -> recommended floor `0.85`
  - `answer_relevancy`: `0.79179` -> recommended floor `0.75`
  - `context_recall`: `0.833333` -> recommended floor `0.75`
  - `context_precision`: `0.618055` -> recommended floor `0.55`
- `hybrid_rrf` (`valid_count=12, failed_count=0` for all 4 metrics, lines 717–746):
  - `faithfulness`: `1.0` -> recommended floor `0.90`
  - `answer_relevancy`: `0.864577` -> recommended floor `0.80`
  - `context_recall`: `0.916667` -> recommended floor `0.85`
  - `context_precision`: `0.706019` -> recommended floor `0.65`
- `hybrid_reranked` (`faithfulness`: `12/0`, others `11/1`, lines 1618–1647):
  - `faithfulness`: `0.972222` -> recommended floor `0.90`
  - `answer_relevancy`: `0.879444` -> recommended floor `0.80`
  - `context_recall`: `0.954545` -> recommended floor `0.85`
  - `context_precision`: `0.795455` -> recommended floor `0.70`

**Rule:** A metric check passes iff:
1. `stats` exists and `stats.mean is not None` and `stats.valid_count > 0`
2. `valid_ratio = stats.valid_count / (stats.valid_count + stats.failed_count) >= min_valid_ratio`
3. `stats.mean >= threshold`
4. If a baseline report is provided and has a non-null mean for `(mode, metric)`: `(stats.mean - baseline_mean) >= -max_regression_delta` (when comparing the baseline report against itself in offline CI, `delta = 0.0`, which passes).

### Pattern 2: Strict `src/` DAG & Atomic Secret-Free Reporting
**What:** `src/eval_benchmark.py` imports only from `src.config`, `src.eval_dataset`, and `src.eval_scoring`. It serializes `BenchmarkReport` with `json.dumps(..., indent=2, ensure_ascii=False, allow_nan=False)` and writes both JSON and Markdown via `_atomic_write_text()`. All CLI errors pass through `_redact_secrets()`.
**When to use:** On every benchmark run (offline or `--live`).

### Anti-Patterns to Avoid
- **Rejecting `failed_count > 0` unconditionally:** The tracked PQC baseline has `failed_count: 1` in `hybrid_reranked` (`Partially_Hybrid_PQC_Auth_eval_report.json:1631,1638,1645`). Hard-failing on `failed_count > 0` would break D-02 offline CI immediately.
- **Mutating tracked `data/eval_results/Partially_Hybrid_PQC_Auth_benchmark_*` in CI without `--output`:** In CI `offline-validation`, pass `--output` to a runner temp path (e.g., `${{ runner.temp }}/eval_benchmark_report.json`) and upload that artifact, keeping the git working tree clean.
- **Echoing or printing `GEMINI_API_KEY` in GitHub Actions logs:** Never run `echo "$GEMINI_API_KEY"`; only check `[ -n "$GEMINI_API_KEY" ]` (or `[ -z "$GEMINI_API_KEY" ]`) and pass via `env:`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Atomic file persistence | Direct `Path.write_text()` | `_atomic_write_text` from `src/eval_dataset.py` | Already implements `NamedTemporaryFile` + `os.fsync` + `os.replace` in UTF-8 (`SRS.md:83`). |
| Report schema validation | Raw `dict.get()` chains | `EvalReport.model_validate_json()` from `src/eval_scoring.py` | Enforces Phase 3 Pydantic v2 schema and catches malformed JSON immediately. |
| Secret redaction in CLI errors | Custom regexes | `_redact_secrets` from `src/eval_scoring.py:189-197` | Already strips `AIza...` and `GEMINI_API_KEY=...` / `GOOGLE_API_KEY=...` patterns. |
| Live RAGAS re-scoring | Re-implementing retrieval/judge loop | `run_evaluation()` from `src/eval_scoring.py:739` | Already handles `is_api_key_configured()`, isolated `EVAL_CHROMA_DIR`, Free Tier retries, and model rotation. |

**Key insight:** Phase 3 already built the hardest parts (`EvalReport`, `run_evaluation()`, `_atomic_write_text()`, `_redact_secrets()`). Phase 4 is a clean policy, comparison, CLI, and CI orchestration layer on top of them.

## Common Pitfalls

### Pitfall 1: `.gitignore` Excludes `*.pdf` — Live `workflow_dispatch` Needs PDF Awareness
**What goes wrong:** Running `src/eval_benchmark.py --live` (or `src/eval_scoring.py`) in GitHub Actions fails with `FileNotFoundError: Source PDF does not exist: .../assets/Partially_Hybrid_PQC_Auth.pdf` because `.gitignore:23` contains `*.pdf` and `git ls-files assets/` returns empty [VERIFIED: `.gitignore:23`, `git ls-files assets/ data/`].
**Why it happens:** PDFs are intentionally excluded from git, while `data/eval_datasets/*.jsonl` and `data/eval_results/*.json` are tracked.
**How to avoid:** Keep `push`/`pull_request` CI 100% offline using the tracked `EvalReport` JSON. In the manual `workflow_dispatch` live job, add a pre-flight file check (`test -f "$PDF_PATH"`) with a clear diagnostic message (or accept an optional `pdf_url` input) before invoking `--live`.
**Warning signs:** `FileNotFoundError` in `run_evaluation()` -> `_resolve_source_pdf()`.

### Pitfall 2: PyYAML 1.1 Parses `on:` in GitHub Actions YAML as Boolean `True`
**What goes wrong:** If `tests/test_eval_benchmark.py` parses `.github/workflows/eval_ci.yml` with `yaml.safe_load(text)` and checks `"on" in workflow`, it raises `AssertionError` because PyYAML implements YAML 1.1 where unquoted `on` is a boolean `True`.
**Why it happens:** PyYAML 6.0.3 (`yaml.safe_load`) treats `on`/`off`/`yes`/`no` as booleans.
**How to avoid:** Check `workflow.get("on") or workflow.get(True)` in any YAML validation test.
**Warning signs:** `KeyError: 'on'` in offline workflow tests.

### Pitfall 3: `PYTHONPATH` / Working Directory in Direct Script Execution
**What goes wrong:** Running `python src/eval_benchmark.py` from repo root without `PYTHONPATH=.` fails with `ModuleNotFoundError: No module named 'src'` unless `PROJECT_ROOT` is prepended to `sys.path`.
**Why it happens:** Python sets `sys.path[0]` to `src/` when executing `python src/eval_benchmark.py`.
**How to avoid:** Include the exact `PROJECT_ROOT` `sys.path.insert(0, str(PROJECT_ROOT))` bootstrap used in `src/eval_scoring.py:21-23`.

### Pitfall 4: `NaN` / `Infinity` in Computed Deltas
**What goes wrong:** `json.dumps(..., allow_nan=False)` raises `ValueError: Out of range float values are not JSON compliant` if any computed delta or ratio is `NaN` or `inf`.
**Why it happens:** Unchecked division by zero (`valid_count + failed_count == 0`) or unsanitized floats.
**How to avoid:** Guard `total_count == 0` explicitly (`valid_ratio = 0.0`) and reuse `_sanitize_score()` or `round(..., 6)` on finite floats only.

## Code Examples

### Benchmark Comparison & Markdown Table Format (D-06)
```python
# Source: Phase 04 design aligned with src/eval_scoring.py:571-651 & 04-CONTEXT.md D-06
def render_benchmark_markdown(report: BenchmarkReport) -> str:
    verdict = "PASS" if report.passed else "FAIL"
    lines = [
        "# Vidya Regression Benchmark Summary",
        "",
        f"**Overall Verdict:** **{verdict}** ({report.passed_checks}/{report.total_checks} checks passed)",
        "",
        f"- **Candidate Report:** `{report.report_path}`",
        f"- **Baseline Report:** `{report.baseline_path or 'None (floor-only)'}`",
        f"- **Generated At:** `{report.generated_at}`",
        "",
        "## Per-Mode Threshold & Baseline Comparison",
        "",
        "| Mode | Metric | Actual | Threshold | Baseline | Delta | Status |",
        "|------|--------|--------|-----------|----------|-------|--------|",
    ]
    for check in report.checks:
        actual = f"{check.actual:.4f}" if check.actual is not None else "N/A"
        thresh = f"{check.threshold:.4f}"
        base = f"{check.baseline:.4f}" if check.baseline is not None else "N/A"
        delta = f"{check.delta:+.4f}" if check.delta is not None else "N/A"
        status = "**FAIL**" if not check.passed else "PASS"
        lines.append(
            f"| `{check.mode}` | `{check.metric}` | {actual} | {thresh} | {base} | {delta} | {status} |"
        )
    lines.append("")
    return "\n".join(lines)
```

### GitHub Actions Secret Guard & Offline/Live Split (D-01..D-04)
```yaml
# Source: GitHub Actions docs [CITED: github.com/actions/setup-python] & 04-CONTEXT.md D-01..D-04
on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:
    inputs:
      run_live_eval:
        description: "Run live Gemini RAGAS evaluation (uses GEMINI_API_KEY secret)"
        type: boolean
        default: false
      max_samples:
        description: "Max QA samples for live evaluation"
        type: string
        default: "12"
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Manual inspection of `Partially_Hybrid_PQC_Auth_eval_summary.md` | Automated `src/eval_benchmark.py` threshold + delta gating with exit code `0`/`1` | Phase 04 (`v0.5.0`) | Blocks retrieval or grounding regressions before merge or `v0.6` deployment. |
| Local-only ad-hoc script runs | GitHub Actions `eval_ci.yml` offline CI on every `push`/`PR` + manual `workflow_dispatch` live gate | Phase 04 (`v0.5.0`) | Zero Free Tier quota burn on routine PRs while enforcing full offline + threshold verification. |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Threshold margins of ~0.05–0.08 below Phase 3 PQC baseline (`0.90` faithfulness / `0.80` answer_relevancy / `0.85` context_recall / `0.70` context_precision for `hybrid_reranked`) appropriately balance LLM judge variance against regression sensitivity. | Architecture Patterns | Easily tuned in `src/config.py` or via `--thresholds` JSON without code changes. |
| A2 | GitHub Actions `ubuntu-latest` runner installs `requirements.txt` cleanly on Python `3.13` without OS-level build failures for `chromadb` / `flashrank`. | CI/CD Workflow | Low risk (pure wheels exist for Linux x86_64 Python 3.11–3.13); if an issue arises, Python `3.11` or `3.12` can be selected in `setup-python`. |

## Open Questions (RESOLVED)

1. **Live `workflow_dispatch` PDF availability — RESOLVED**
   - What we know: `assets/Partially_Hybrid_PQC_Auth.pdf` is gitignored (`*.pdf` in `.gitignore:23`), so a fresh GitHub Actions runner will not have it checked out.
   - Decision: `.github/workflows/eval_ci.yml` adds an optional `pdf_url` `workflow_dispatch` input (downloading the PDF if provided) and runs a pre-flight `test -f` check that fails fast with a clear message if the target PDF is absent, while `offline-validation` never depends on it (`04-02-PLAN.md` Task 1).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python (`venv\Scripts\python.exe`) | Local tests & CLI | ✓ | `3.13.15` | — |
| `ragas` + `langchain` + `chromadb` | `test_eval_scoring.py` & `--live` | ✓ | `ragas 0.4.4` (in `venv`) | Offline tests mock `ragas` when needed |
| `PyYAML` (`yaml`) | Workflow YAML validation test | ✓ | `6.0.3` (in `venv`) | String/regex checks if absent |
| `git` | Tracked files & commits | ✓ | Installed | — |
| GitHub Actions Runner | `.github/workflows/eval_ci.yml` | Remote | `ubuntu-latest` | Local execution of exact CI commands |

**Missing dependencies with no fallback:** None for local development/testing. (Note: system `python` outside `venv` lacks `ragas`; always invoke `.\venv\Scripts\python.exe` locally.)

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Standalone Python `assert` scripts (`__main__` runner, matching `tests/test_sanity.py`) |
| Config file | None (`pytest` is not in `requirements.txt` or `venv`) |
| Quick run command | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` |
| Full suite command | `.\venv\Scripts\python.exe tests/test_sanity.py; .\venv\Scripts\python.exe tests/test_eval_dataset.py; .\venv\Scripts\python.exe tests/test_eval_scoring.py; .\venv\Scripts\python.exe tests/test_eval_benchmark.py` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| EVAL-05 | Config threshold defaults (`DEFAULT_EVAL_THRESHOLDS`, baseline path) & tracked baseline passes | unit | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` | ❌ Wave 0 |
| EVAL-05 | Threshold failure (`mean < threshold`), missing/null metric (`valid_count == 0`), and relative-drop regression (`delta < -max_regression`) return exit code `1` | unit | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` | ❌ Wave 0 |
| EVAL-05 | Atomic JSON (`allow_nan=False`) + Markdown (`PASS`/`FAIL` banner + 7-column table) persistence & secret redaction | unit | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` | ❌ Wave 0 |
| EVAL-05 | `--live` mode delegates to `run_evaluation()` (mocked offline) and gates on `is_api_key_configured()` | unit (mocked) | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` | ❌ Wave 0 |
| EVAL-06 | CLI end-to-end exit code `0` on `Partially_Hybrid_PQC_Auth_eval_report.json` and `1` on degraded report | integration (offline) | `.\venv\Scripts\python.exe src/eval_benchmark.py --report data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json --output <tmp>` | ❌ Wave 0 |
| EVAL-06 | `.github/workflows/eval_ci.yml` valid YAML with `push`/`pull_request` offline job, `workflow_dispatch` live job, `pip` cache, and secret guard | structural | `.\venv\Scripts\python.exe tests/test_eval_benchmark.py` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `.\venv\Scripts\python.exe tests/test_eval_benchmark.py`
- **Per wave merge:** Full 4-script offline suite + `src/eval_benchmark.py` baseline CLI check
- **Phase gate:** Full suite green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `tests/test_eval_benchmark.py` — covers `EVAL-05` and `EVAL-06` offline unit, CLI, and workflow YAML validation tests
- [ ] `src/eval_benchmark.py` — benchmark harness & CLI implementation
- [ ] `.github/workflows/eval_ci.yml` — CI workflow definition

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | N/A (CI uses GitHub Actions `secrets.GEMINI_API_KEY` only on manual `workflow_dispatch`) |
| V3 Session Management | No | N/A |
| V4 Access Control | Yes (CI/Secrets) | `workflow_dispatch`-only live job; `push`/`pull_request` runs offline with zero secret access |
| V5 Input Validation | Yes | Pydantic `EvalReport.model_validate_json()` + CLI validation (`min_valid_ratio`, `max_regression >= 0`) |
| V6 Cryptography | No | N/A |

### Known Threat Patterns for CI & Benchmark Harness

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Secret leakage in CI logs or persisted benchmark reports | Information Disclosure | Never `echo` `GEMINI_API_KEY`; gate live calls with `is_api_key_configured()`; sanitize errors with `_redact_secrets()` |
| Untrusted PR running with repository secrets (`pull_request_target`) | Elevation of Privilege | Use `pull_request` (not `pull_request_target`) for `offline-validation` with zero secrets |
| `NaN`/`Infinity` corrupting JSON benchmark reports | Tampering / Integrity | Enforce `allow_nan=False` in `json.dumps()` and `_atomic_write_text()` |

## Sources

### Primary (HIGH confidence)
- `src/config.py` — centralized paths, `DEFAULT_TEMPERATURE = 0.0`, `EVAL_RETRIEVAL_MODES`, `is_api_key_configured()`
- `src/eval_scoring.py` — `EvalReport`, `ModeAggregateSummary`, `MetricAggregateStats`, `run_evaluation()`, `_redact_secrets()`, `METRIC_NAMES`
- `src/eval_dataset.py` — `_atomic_write_text()`
- `data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json` & `_eval_summary.md` — calibrated Phase 3 PQC baseline metrics and `failed_count` structure
- `.gitignore` & `git ls-files assets/ data/` — verified `*.pdf` exclusion and tracked evaluation datasets/reports
- `tests/test_sanity.py`, `tests/test_eval_dataset.py`, `tests/test_eval_scoring.py` — verified offline test runner pattern

### Secondary (MEDIUM confidence)
- [github.com/actions/setup-python](https://github.com/actions/setup-python) — `cache: 'pip'` configuration with `requirements.txt`
- [github.com/actions/checkout](https://github.com/actions/checkout) & [github.com/actions/upload-artifact](https://github.com/actions/upload-artifact) — standard CI action usage

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — zero new PyPI dependencies; all existing modules and schemas verified directly in repo.
- Architecture: HIGH — `EvalReport`, `_atomic_write_text`, `_redact_secrets`, and `run_evaluation()` contracts read verbatim.
- Pitfalls: HIGH — `.gitignore` `*.pdf` exclusion, `hybrid_reranked` `failed_count=1`, and PyYAML `on:` boolean key verified empirically.

**Research date:** 2026-12-08
**Valid until:** 2027-01-07 (30 days — stable Python/GitHub Actions domain)
