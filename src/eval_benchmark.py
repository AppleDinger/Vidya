"""
Regression Benchmark Harness for Vidya Automated RAGAS Evaluation.

Enforces configurable per-mode RAGAS metric floors, relative-drop regression
deltas against a reference baseline EvalReport, and minimum valid-sample
ratios, persisting atomic strict-JSON and Markdown benchmark reports.
"""

import argparse
import copy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from typing import Dict, List, Optional, Sequence, Tuple

# Ensure project root is on sys.path for direct script execution
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import BaseModel

from src.config import (
    DEFAULT_EVAL_BASELINE_REPORT_PATH,
    DEFAULT_EVAL_BENCHMARK_REPORT_PATH,
    DEFAULT_EVAL_DATASET_PATH,
    DEFAULT_EVAL_MAX_REGRESSION_DELTA,
    DEFAULT_EVAL_MIN_VALID_RATIO,
    DEFAULT_EVAL_SCHEMA_VERSION,
    DEFAULT_EVAL_THRESHOLDS,
    DEFAULT_LLM_MODEL,
    DEFAULT_RETRIEVAL_K,
    EVAL_CHROMA_DIR,
    EVAL_RETRIEVAL_MODES,
    is_api_key_configured,
)
from src.eval_dataset import _atomic_write_text, _to_repo_posix_path
from src.eval_scoring import (
    EvalReport,
    METRIC_NAMES,
    _redact_secrets,
    _sanitize_score,
    run_evaluation,
)


class BenchmarkCheckRecord(BaseModel):
    """Result of a single (mode, metric) threshold and regression gate check."""

    mode: str
    metric: str
    actual: Optional[float]
    threshold: float
    baseline: Optional[float] = None
    delta: Optional[float] = None
    valid_count: int = 0
    failed_count: int = 0
    valid_ratio: float = 0.0
    passed: bool
    reason: str


class BenchmarkReport(BaseModel):
    """Top-level regression benchmark report persisted to JSON and Markdown."""

    schema_version: str
    report_path: str
    baseline_path: Optional[str] = None
    generated_at: str
    max_regression_delta: float
    min_valid_ratio: float
    modes_checked: List[str]
    total_checks: int
    passed_checks: int
    failed_checks: int
    passed: bool
    checks: List[BenchmarkCheckRecord]


def load_eval_report(report_path: str | Path) -> EvalReport:
    """Loads and validates a Phase 3 `EvalReport` JSON file."""
    path = Path(report_path)
    if not path.exists():
        raise FileNotFoundError(f"Evaluation report does not exist: {path}")
    return EvalReport.model_validate_json(path.read_text(encoding="utf-8"))


def load_thresholds_override(thresholds_path: str | Path) -> Dict[str, Dict[str, float]]:
    """
    Loads a JSON thresholds override file, validates structure and numeric bounds
    in [0.0, 1.0], and merges onto a deep copy of `DEFAULT_EVAL_THRESHOLDS`.
    """
    path = Path(thresholds_path)
    if not path.exists():
        raise FileNotFoundError(f"Thresholds override file does not exist: {path}")

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in thresholds override file {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError("Thresholds override JSON must be a top-level object mapping mode -> metrics.")

    merged = copy.deepcopy(DEFAULT_EVAL_THRESHOLDS)
    for mode, metric_map in raw.items():
        if not isinstance(mode, str) or not isinstance(metric_map, dict):
            raise ValueError(
                f"Thresholds entry for mode '{mode}' must be an object mapping metric -> float."
            )
        target_mode = merged.setdefault(mode, {})
        for metric, value in metric_map.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(
                    f"Threshold for {mode}.{metric} must be a number in [0.0, 1.0], got {type(value).__name__}"
                )
            numeric = float(value)
            if math.isnan(numeric) or math.isinf(numeric) or numeric < 0.0 or numeric > 1.0:
                raise ValueError(
                    f"Threshold for {mode}.{metric} must be a finite number in [0.0, 1.0], got {value}"
                )
            target_mode[str(metric)] = round(numeric, 6)

    return merged


def _parse_modes_arg(raw_modes: Optional[Sequence[str]]) -> Optional[List[str]]:
    """Parses space- or comma-separated mode tokens from CLI arguments."""
    if not raw_modes:
        return None
    parsed: List[str] = []
    for token in raw_modes:
        for part in token.split(","):
            cleaned = part.strip()
            if cleaned:
                parsed.append(cleaned)
    return parsed or None


def _validate_gate_bounds(max_regression_delta: float, min_valid_ratio: float) -> None:
    """Validates numeric bounds for regression delta and minimum valid ratio."""
    if math.isnan(max_regression_delta) or math.isinf(max_regression_delta) or max_regression_delta < 0.0:
        raise ValueError(
            f"--max-regression must be a finite number >= 0.0, got {max_regression_delta}"
        )
    if (
        math.isnan(min_valid_ratio)
        or math.isinf(min_valid_ratio)
        or min_valid_ratio <= 0.0
        or min_valid_ratio > 1.0
    ):
        raise ValueError(
            f"--min-valid-ratio must be a finite number in (0.0, 1.0], got {min_valid_ratio}"
        )


def evaluate_benchmark(
    candidate: EvalReport,
    report_path: str | Path,
    baseline: Optional[EvalReport] = None,
    baseline_path: Optional[str | Path] = None,
    thresholds: Optional[Dict[str, Dict[str, float]]] = None,
    modes: Optional[Sequence[str]] = None,
    max_regression_delta: float = DEFAULT_EVAL_MAX_REGRESSION_DELTA,
    min_valid_ratio: float = DEFAULT_EVAL_MIN_VALID_RATIO,
) -> BenchmarkReport:
    """
    Evaluates a candidate `EvalReport` against per-mode metric thresholds,
    minimum valid-sample ratio, and optional baseline regression delta.
    """
    _validate_gate_bounds(max_regression_delta, min_valid_ratio)

    effective_thresholds = thresholds if thresholds is not None else DEFAULT_EVAL_THRESHOLDS
    default_thresholds = effective_thresholds.get("default", {})
    selected_modes = list(modes) if modes else list(candidate.modes_evaluated)
    if not selected_modes:
        raise ValueError("No retrieval modes specified or present in candidate report.")

    checks: List[BenchmarkCheckRecord] = []

    for mode in selected_modes:
        mode_summary = candidate.summaries.get(mode)
        base_summary = baseline.summaries.get(mode) if baseline is not None else None
        mode_thresholds = effective_thresholds.get(mode, default_thresholds)

        for metric in METRIC_NAMES:
            threshold = float(mode_thresholds.get(metric, default_thresholds.get(metric, 0.0)))
            stats = mode_summary.metrics.get(metric) if mode_summary is not None else None
            base_stats = base_summary.metrics.get(metric) if base_summary is not None else None

            base_val = _sanitize_score(base_stats.mean) if base_stats is not None else None

            if stats is None:
                checks.append(
                    BenchmarkCheckRecord(
                        mode=mode,
                        metric=metric,
                        actual=None,
                        threshold=threshold,
                        baseline=base_val,
                        delta=None,
                        valid_count=0,
                        failed_count=0,
                        valid_ratio=0.0,
                        passed=False,
                        reason=f"Missing metric '{metric}' for mode '{mode}'",
                    )
                )
                continue

            valid_count = int(stats.valid_count)
            failed_count = int(stats.failed_count)
            total_count = valid_count + failed_count
            valid_ratio = round(valid_count / total_count, 6) if total_count > 0 else 0.0
            actual = _sanitize_score(stats.mean)
            delta = (
                _sanitize_score(actual - base_val)
                if actual is not None and base_val is not None
                else None
            )

            failures: List[str] = []
            if actual is None:
                failures.append("mean score is null/NaN")
            if valid_count <= 0:
                failures.append("valid_count is 0")
            elif valid_ratio < min_valid_ratio:
                failures.append(
                    f"valid_ratio {valid_ratio:.4f} < min_valid_ratio {min_valid_ratio:.4f}"
                )
            if actual is not None and actual < threshold:
                failures.append(f"actual {actual:.4f} < threshold {threshold:.4f}")
            if delta is not None and delta < -max_regression_delta:
                failures.append(
                    f"regression delta {delta:+.4f} < -{max_regression_delta:.4f}"
                )

            passed = len(failures) == 0
            reason = "OK" if passed else "; ".join(failures)

            checks.append(
                BenchmarkCheckRecord(
                    mode=mode,
                    metric=metric,
                    actual=actual,
                    threshold=threshold,
                    baseline=base_val,
                    delta=delta,
                    valid_count=valid_count,
                    failed_count=failed_count,
                    valid_ratio=valid_ratio,
                    passed=passed,
                    reason=reason,
                )
            )

    total_checks = len(checks)
    passed_checks = sum(1 for c in checks if c.passed)
    failed_checks = total_checks - passed_checks

    return BenchmarkReport(
        schema_version=DEFAULT_EVAL_SCHEMA_VERSION,
        report_path=_to_repo_posix_path(Path(report_path)),
        baseline_path=_to_repo_posix_path(Path(baseline_path)) if baseline_path else None,
        generated_at=datetime.now(timezone.utc).isoformat(),
        max_regression_delta=round(float(max_regression_delta), 6),
        min_valid_ratio=round(float(min_valid_ratio), 6),
        modes_checked=selected_modes,
        total_checks=total_checks,
        passed_checks=passed_checks,
        failed_checks=failed_checks,
        passed=(failed_checks == 0 and total_checks > 0),
        checks=checks,
    )


def render_benchmark_markdown(report: BenchmarkReport) -> str:
    """Renders a human-readable Markdown summary of the regression benchmark."""
    verdict = "PASS" if report.passed else "FAIL"
    lines = [
        "# Vidya Regression Benchmark Summary",
        "",
        f"**Overall Verdict:** **{verdict}** ({report.passed_checks}/{report.total_checks} checks passed)",
        "",
        f"- **Candidate Report:** `{report.report_path}`",
        f"- **Baseline Report:** `{report.baseline_path or 'None (floor-only)'}`",
        f"- **Generated At:** `{report.generated_at}`",
        f"- **Max Regression Delta:** `{report.max_regression_delta:.4f}`",
        f"- **Min Valid Ratio:** `{report.min_valid_ratio:.4f}`",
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
        status = "PASS" if check.passed else "**FAIL**"
        lines.append(
            f"| `{check.mode}` | `{check.metric}` | {actual} | {thresh} | {base} | {delta} | {status} |"
        )

    if report.failed_checks > 0:
        lines.extend(["", "## Failed Checks", ""])
        for check in report.checks:
            if not check.passed:
                lines.append(f"- `{check.mode}` / `{check.metric}`: {check.reason}")

    lines.append("")
    return "\n".join(lines)


def save_benchmark_report(
    report: BenchmarkReport,
    output_path: str | Path,
) -> Tuple[Path, Path]:
    """
    Atomically persists `BenchmarkReport` as strict JSON (`allow_nan=False`)
    and a sibling Markdown summary.
    """
    json_path = Path(output_path)
    if json_path.name.endswith("_benchmark_report.json"):
        md_name = json_path.name.replace("_benchmark_report.json", "_benchmark_summary.md")
    else:
        md_name = f"{json_path.stem}_summary.md"
    md_path = json_path.with_name(md_name)

    json_payload = (
        json.dumps(
            report.model_dump(),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )
    md_payload = render_benchmark_markdown(report)

    _atomic_write_text(json_path, json_payload)
    _atomic_write_text(md_path, md_payload)
    return json_path, md_path


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint for Vidya RAGAS regression benchmarking."""
    parser = argparse.ArgumentParser(
        description="Run RAGAS regression benchmark threshold and baseline checks."
    )
    parser.add_argument(
        "--report",
        type=str,
        default=str(DEFAULT_EVAL_BASELINE_REPORT_PATH),
        help="Path to candidate EvalReport JSON file.",
    )
    parser.add_argument(
        "--baseline",
        type=str,
        default=str(DEFAULT_EVAL_BASELINE_REPORT_PATH),
        help="Path to reference baseline EvalReport JSON file (or 'none' for floor-only).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(DEFAULT_EVAL_BENCHMARK_REPORT_PATH),
        help="Output JSON benchmark report path (sibling Markdown summary is also written).",
    )
    parser.add_argument(
        "--max-regression",
        type=float,
        default=DEFAULT_EVAL_MAX_REGRESSION_DELTA,
        help="Maximum allowed negative delta vs baseline before failing.",
    )
    parser.add_argument(
        "--min-valid-ratio",
        type=float,
        default=DEFAULT_EVAL_MIN_VALID_RATIO,
        help="Minimum required valid_count / total_count ratio per metric in (0.0, 1.0].",
    )
    parser.add_argument(
        "--thresholds",
        type=str,
        default=None,
        help="Optional JSON file overriding DEFAULT_EVAL_THRESHOLDS.",
    )
    parser.add_argument(
        "--modes",
        nargs="+",
        default=None,
        help=f"Optional subset of retrieval modes to check ({', '.join(EVAL_RETRIEVAL_MODES.keys())}).",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Run live RAGAS evaluation via run_evaluation() before benchmark gating (requires GEMINI_API_KEY).",
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default=str(DEFAULT_EVAL_DATASET_PATH),
        help="Path to the synthetic QA evaluation JSONL dataset (used with --live).",
    )
    parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Maximum number of QA samples to evaluate (used with --live).",
    )
    parser.add_argument(
        "--k",
        "--retrieval-k",
        dest="k",
        type=int,
        default=DEFAULT_RETRIEVAL_K,
        help="Number of chunks retrieved per query (used with --live).",
    )
    parser.add_argument(
        "--judge-model",
        type=str,
        default=DEFAULT_LLM_MODEL,
        help="Gemini model used for RAG inference and RAGAS judging (used with --live).",
    )
    parser.add_argument(
        "--pdf",
        type=str,
        default=None,
        help="Optional override path to source PDF (used with --live).",
    )
    parser.add_argument(
        "--chroma-dir",
        type=str,
        default=str(EVAL_CHROMA_DIR),
        help="Isolated ChromaDB directory for evaluation indexing (used with --live).",
    )
    parser.add_argument(
        "--rebuild-index",
        action="store_true",
        help="Force rebuild of the isolated evaluation ChromaDB index (used with --live).",
    )
    args = parser.parse_args(argv)

    try:
        _validate_gate_bounds(args.max_regression, args.min_valid_ratio)
        thresholds = (
            load_thresholds_override(args.thresholds)
            if args.thresholds
            else None
        )
        selected_modes = _parse_modes_arg(args.modes)

        if args.live:
            if not is_api_key_configured():
                raise RuntimeError(
                    "GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured. "
                    "Set GEMINI_API_KEY in .env or environment variables before running --live benchmark evaluation."
                )
            live_modes = selected_modes or list(EVAL_RETRIEVAL_MODES.keys())
            invalid_live_modes = [m for m in live_modes if m not in EVAL_RETRIEVAL_MODES]
            if invalid_live_modes:
                raise ValueError(
                    f"Unknown retrieval mode(s): {invalid_live_modes}. "
                    f"Valid modes: {list(EVAL_RETRIEVAL_MODES.keys())}"
                )
            candidate, live_json_path, _ = run_evaluation(
                dataset_path=args.dataset,
                modes=live_modes,
                max_samples=args.max_samples,
                retrieval_k=args.k,
                judge_model=args.judge_model,
                pdf_path=args.pdf,
                chroma_dir=args.chroma_dir,
                rebuild_index=args.rebuild_index,
            )
            report_path: str | Path = live_json_path
        else:
            candidate = load_eval_report(args.report)
            report_path = args.report

        if selected_modes:
            available_modes = set(candidate.modes_evaluated) | set(candidate.summaries.keys())
            unknown_modes = [m for m in selected_modes if m not in available_modes]
            if unknown_modes:
                raise ValueError(
                    f"Unknown or unevaluated retrieval mode(s): {unknown_modes}. "
                    f"Available modes: {sorted(available_modes)}"
                )

        baseline_arg = (args.baseline or "").strip()
        if baseline_arg.lower() in {"", "none"}:
            baseline = None
            baseline_path = None
        else:
            baseline = load_eval_report(baseline_arg)
            baseline_path = baseline_arg

        report = evaluate_benchmark(
            candidate=candidate,
            report_path=report_path,
            baseline=baseline,
            baseline_path=baseline_path,
            thresholds=thresholds,
            modes=selected_modes,
            max_regression_delta=args.max_regression,
            min_valid_ratio=args.min_valid_ratio,
        )
        json_path, md_path = save_benchmark_report(report, args.output)
        verdict = "PASS" if report.passed else "FAIL"
        print(
            f"Benchmark {verdict}: {report.passed_checks}/{report.total_checks} checks passed."
        )
        print(f"Saved benchmark JSON report: {json_path}")
        print(f"Saved benchmark Markdown summary: {md_path}")
        return 0 if report.passed else 1
    except Exception as exc:
        print(f"ERROR: {_redact_secrets(str(exc))}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
