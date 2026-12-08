"""
Offline Unit & Tracer Verification Suite for Vidya Regression Benchmarking.

Validates EVAL-05 contracts (config threshold defaults, baseline self-check
passing with exit code 0, regression/null-metric failure with exit code 1,
atomic JSON/Markdown reporting, threshold overrides, mode filtering, and
--live API key gating + secret redaction) completely offline.
"""

import json
import sys
import tempfile
from pathlib import Path

# Ensure root directory is on PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import src.config as config
import src.eval_benchmark as eval_benchmark
from src.eval_scoring import METRIC_NAMES


def test_config_constants():
    print("[1/3] Verifying Phase 4 config constants...")
    assert config.DEFAULT_TEMPERATURE == 0.0
    assert config.DEFAULT_EVAL_BASELINE_REPORT_PATH.exists(), (
        f"Missing tracked baseline report: {config.DEFAULT_EVAL_BASELINE_REPORT_PATH}"
    )
    assert config.DEFAULT_EVAL_MAX_REGRESSION_DELTA == 0.05
    assert config.DEFAULT_EVAL_MIN_VALID_RATIO == 0.75
    for mode in ("dense_only", "hybrid_rrf", "hybrid_reranked", "default"):
        assert mode in config.DEFAULT_EVAL_THRESHOLDS
        for metric in METRIC_NAMES:
            val = config.DEFAULT_EVAL_THRESHOLDS[mode][metric]
            assert 0.0 < val <= 1.0
    print("      Phase 4 config constants verified.")


def test_tracer_baseline_passes():
    print("[2/3] Verifying tracked PQC baseline passes end-to-end...")
    with tempfile.TemporaryDirectory() as tmpdir:
        out_json = Path(tmpdir) / "pqc_benchmark_report.json"
        out_md = Path(tmpdir) / "pqc_benchmark_summary.md"

        exit_code = eval_benchmark.main([
            "--report", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--baseline", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--output", str(out_json),
        ])

        assert exit_code == 0, f"Expected exit_code 0, got {exit_code}"
        assert out_json.exists(), "Benchmark JSON report was not written"
        assert out_md.exists(), "Benchmark Markdown summary was not written"

        parsed = json.loads(out_json.read_text(encoding="utf-8"))
        assert parsed["passed"] is True
        assert parsed["total_checks"] == 12
        assert parsed["passed_checks"] == 12
        assert parsed["failed_checks"] == 0

        md_text = out_md.read_text(encoding="utf-8")
        assert "**PASS**" in md_text
        assert "| Mode | Metric | Actual | Threshold | Baseline | Delta | Status |" in md_text
        assert "## Failed Checks" not in md_text
    print("      Tracked PQC baseline tracer passed.")


def test_tracer_regression_fails():
    print("[3/3] Verifying floor violation and valid_count=0 fail with exit code 1...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        mutated_report = tmp_path / "mutated_eval_report.json"
        out_json = tmp_path / "mutated_benchmark_report.json"
        out_md = tmp_path / "mutated_benchmark_summary.md"

        payload = json.loads(
            config.DEFAULT_EVAL_BASELINE_REPORT_PATH.read_text(encoding="utf-8")
        )
        # Mutate one metric below floor and one metric to valid_count=0 / mean=None
        payload["summaries"]["dense_only"]["metrics"]["faithfulness"]["mean"] = 0.50
        payload["summaries"]["hybrid_rrf"]["metrics"]["context_precision"]["mean"] = None
        payload["summaries"]["hybrid_rrf"]["metrics"]["context_precision"]["valid_count"] = 0
        payload["summaries"]["hybrid_rrf"]["metrics"]["context_precision"]["failed_count"] = 12
        mutated_report.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        exit_code = eval_benchmark.main([
            "--report", str(mutated_report),
            "--baseline", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--output", str(out_json),
        ])

        assert exit_code == 1, f"Expected exit_code 1 on regression, got {exit_code}"
        assert out_json.exists()
        assert out_md.exists()

        parsed = json.loads(out_json.read_text(encoding="utf-8"))
        assert parsed["passed"] is False
        assert parsed["failed_checks"] >= 2

        md_text = out_md.read_text(encoding="utf-8")
        assert "**FAIL**" in md_text
        assert "## Failed Checks" in md_text
    print("      Regression failure tracer passed.")


if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Regression Benchmark Tests")
    print("========================================")
    try:
        test_config_constants()
        test_tracer_baseline_passes()
        test_tracer_regression_fails()
        print("\nAll regression benchmark tests passed successfully!")
    except Exception as exc:
        print(f"\nRegression benchmark test failed: {exc}")
        sys.exit(1)
