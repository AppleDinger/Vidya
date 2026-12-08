"""
Offline Unit & Tracer Verification Suite for Vidya Regression Benchmarking.

Validates EVAL-05 contracts (config threshold defaults, baseline self-check
passing with exit code 0, regression/null-metric failure with exit code 1,
atomic JSON/Markdown reporting, threshold overrides, mode filtering, and
--live API key gating + secret redaction) completely offline.
"""

import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import yaml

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


def test_thresholds_override_and_validation():
    print("[4/9] Verifying load_thresholds_override() merge and validation...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        valid_path = tmp_path / "thresholds_valid.json"
        valid_path.write_text(
            json.dumps({"hybrid_reranked": {"context_precision": 0.72}}),
            encoding="utf-8",
        )
        merged = eval_benchmark.load_thresholds_override(valid_path)
        assert merged["hybrid_reranked"]["context_precision"] == 0.72
        assert merged["hybrid_reranked"]["faithfulness"] == config.DEFAULT_EVAL_THRESHOLDS["hybrid_reranked"]["faithfulness"]
        assert merged["dense_only"]["faithfulness"] == config.DEFAULT_EVAL_THRESHOLDS["dense_only"]["faithfulness"]

        invalid_cases = [
            json.dumps(["not", "a", "dict"]),
            json.dumps({"dense_only": "not_a_dict"}),
            json.dumps({"dense_only": {"faithfulness": True}}),
            json.dumps({"dense_only": {"faithfulness": "0.85"}}),
            json.dumps({"dense_only": {"faithfulness": -0.1}}),
            json.dumps({"dense_only": {"faithfulness": 1.2}}),
        ]
        for idx, raw in enumerate(invalid_cases):
            bad_path = tmp_path / f"bad_{idx}.json"
            bad_path.write_text(raw, encoding="utf-8")
            raised = False
            try:
                eval_benchmark.load_thresholds_override(bad_path)
            except ValueError:
                raised = True
            assert raised, f"Expected ValueError for invalid thresholds case {idx}: {raw}"
    print("      Threshold override merge and validation verified.")


def test_modes_filtering_and_unknown_mode():
    print("[5/9] Verifying --modes subset filtering and unknown mode rejection...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        out_json = tmp_path / "subset_benchmark_report.json"

        exit_code = eval_benchmark.main([
            "--report", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--baseline", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--modes", "dense_only,hybrid_rrf",
            "--output", str(out_json),
        ])
        assert exit_code == 0
        parsed = json.loads(out_json.read_text(encoding="utf-8"))
        assert parsed["modes_checked"] == ["dense_only", "hybrid_rrf"]
        assert parsed["total_checks"] == 8

        bad_exit = eval_benchmark.main([
            "--report", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--modes", "dense_only,unknown_mode",
            "--output", str(tmp_path / "bad_modes.json"),
        ])
        assert bad_exit == 1
    print("      Mode subset filtering and unknown mode rejection verified.")


def test_relative_drop_regression_fails():
    print("[6/9] Verifying relative-drop regression fails even above floor...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        cand_path = tmp_path / "cand_drop.json"
        out_json = tmp_path / "drop_benchmark_report.json"

        payload = json.loads(
            config.DEFAULT_EVAL_BASELINE_REPORT_PATH.read_text(encoding="utf-8")
        )
        # hybrid_rrf faithfulness baseline is 1.0000, floor is 0.90.
        # Setting actual to 0.92 passes floor (>= 0.90) but drops -0.08 (< -0.05).
        payload["summaries"]["hybrid_rrf"]["metrics"]["faithfulness"]["mean"] = 0.92
        cand_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        exit_code = eval_benchmark.main([
            "--report", str(cand_path),
            "--baseline", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--output", str(out_json),
        ])
        assert exit_code == 1
        parsed = json.loads(out_json.read_text(encoding="utf-8"))
        assert parsed["passed"] is False
        failed = [c for c in parsed["checks"] if not c["passed"]]
        assert len(failed) == 1
        assert failed[0]["mode"] == "hybrid_rrf"
        assert failed[0]["metric"] == "faithfulness"
        assert "regression delta" in failed[0]["reason"]
    print("      Relative-drop regression failure verified.")


def test_valid_ratio_gating():
    print("[7/9] Verifying min_valid_ratio gating...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        cand_path = tmp_path / "cand_ratio.json"
        out_json = tmp_path / "ratio_benchmark_report.json"

        payload = json.loads(
            config.DEFAULT_EVAL_BASELINE_REPORT_PATH.read_text(encoding="utf-8")
        )
        # Keep mean high (0.95) but drop valid_count to 6/12 = 0.50 < 0.75
        payload["summaries"]["dense_only"]["metrics"]["faithfulness"]["mean"] = 0.95
        payload["summaries"]["dense_only"]["metrics"]["faithfulness"]["valid_count"] = 6
        payload["summaries"]["dense_only"]["metrics"]["faithfulness"]["failed_count"] = 6
        cand_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        exit_code = eval_benchmark.main([
            "--report", str(cand_path),
            "--baseline", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--output", str(out_json),
        ])
        assert exit_code == 1
        parsed = json.loads(out_json.read_text(encoding="utf-8"))
        failed = [c for c in parsed["checks"] if not c["passed"]]
        assert len(failed) == 1
        assert "valid_ratio" in failed[0]["reason"]
    print("      min_valid_ratio gating verified.")


def test_cli_bounds_and_floor_only_baseline():
    print("[8/9] Verifying CLI bounds validation and --baseline none floor-only mode...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        out_json = tmp_path / "floor_only_benchmark_report.json"

        assert eval_benchmark.main([
            "--report", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--min-valid-ratio", "0",
            "--output", str(tmp_path / "b1.json"),
        ]) == 1
        assert eval_benchmark.main([
            "--report", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--min-valid-ratio", "1.5",
            "--output", str(tmp_path / "b2.json"),
        ]) == 1
        assert eval_benchmark.main([
            "--report", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--max-regression", "-0.1",
            "--output", str(tmp_path / "b3.json"),
        ]) == 1
        assert eval_benchmark.main([
            "--report", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--baseline", str(tmp_path / "nonexistent_baseline.json"),
            "--output", str(tmp_path / "b4.json"),
        ]) == 1

        # --baseline none runs floor-only checks with delta=None
        exit_code = eval_benchmark.main([
            "--report", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
            "--baseline", "none",
            "--output", str(out_json),
        ])
        assert exit_code == 0
        parsed = json.loads(out_json.read_text(encoding="utf-8"))
        assert parsed["baseline_path"] is None
        assert all(c["baseline"] is None and c["delta"] is None for c in parsed["checks"])
    print("      CLI bounds validation and floor-only mode verified.")


def test_live_gating_and_secret_redaction():
    print("[9/9] Verifying --live API key gating, mocked delegation, and secret redaction...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        out_json = tmp_path / "live_benchmark_report.json"

        # 1. Unconfigured API key must fail before calling run_evaluation()
        with patch.object(eval_benchmark, "is_api_key_configured", return_value=False), \
             patch.object(eval_benchmark, "run_evaluation") as mock_run:
            buf = io.StringIO()
            with redirect_stdout(buf):
                exit_code = eval_benchmark.main([
                    "--live",
                    "--baseline", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
                    "--output", str(out_json),
                ])
            assert exit_code == 1
            assert not mock_run.called, "run_evaluation() must not be called when API key is unconfigured"
            assert "GEMINI_API_KEY" in buf.getvalue()

        # 2. Configured API key delegates to run_evaluation() and evaluates the returned report
        baseline_report = eval_benchmark.load_eval_report(config.DEFAULT_EVAL_BASELINE_REPORT_PATH)
        with patch.object(eval_benchmark, "is_api_key_configured", return_value=True), \
             patch.object(
                 eval_benchmark,
                 "run_evaluation",
                 return_value=(baseline_report, tmp_path / "live_eval.json", tmp_path / "live_eval.md"),
             ) as mock_run:
            exit_code = eval_benchmark.main([
                "--live",
                "--max-samples", "2",
                "--k", "4",
                "--baseline", str(config.DEFAULT_EVAL_BASELINE_REPORT_PATH),
                "--output", str(out_json),
            ])
            assert exit_code == 0
            assert mock_run.called
            assert out_json.exists()

        # 3. Secrets in exception messages must be redacted
        with patch.object(eval_benchmark, "is_api_key_configured", return_value=True), \
             patch.object(
                 eval_benchmark,
                 "run_evaluation",
                 side_effect=RuntimeError("Auth failed for AIzaSyFakeKey1234567890 and GEMINI_API_KEY=secret_tok_99"),
             ):
            buf = io.StringIO()
            with redirect_stdout(buf):
                exit_code = eval_benchmark.main([
                    "--live",
                    "--output", str(out_json),
                ])
            output = buf.getvalue()
            assert exit_code == 1
            assert "AIzaSyFakeKey1234567890" not in output
            assert "secret_tok_99" not in output
            assert "[REDACTED]" in output
    print("      --live gating, mocked delegation, and secret redaction verified.")


def test_ci_workflow_yaml():
    print("[10/10] Verifying .github/workflows/eval_ci.yml structure and security guards...")
    workflow_path = PROJECT_ROOT / ".github" / "workflows" / "eval_ci.yml"
    assert workflow_path.exists(), f"Missing CI workflow: {workflow_path}"

    raw_text = workflow_path.read_text(encoding="utf-8")
    workflow = yaml.safe_load(raw_text)
    assert isinstance(workflow, dict), "eval_ci.yml must parse to a YAML mapping"

    # PyYAML 1.1 parses bare `on:` as boolean True
    triggers = workflow.get("on") or workflow.get(True)
    assert isinstance(triggers, dict), "eval_ci.yml must define 'on' triggers"
    assert "push" in triggers, "push trigger missing"
    assert "pull_request" in triggers, "pull_request trigger missing"
    assert "workflow_dispatch" in triggers, "workflow_dispatch trigger missing"
    assert "pull_request_target" not in triggers, "pull_request_target must NOT be used"

    jobs = workflow.get("jobs", {})
    assert "offline-validation" in jobs, "offline-validation job missing"
    assert "live-ragas-benchmark" in jobs, "live-ragas-benchmark job missing"

    offline_job = jobs["offline-validation"]
    offline_serialized = yaml.safe_dump(offline_job)
    assert "secrets.GEMINI_API_KEY" not in offline_serialized, (
        "offline-validation must not reference secrets.GEMINI_API_KEY"
    )
    setup_steps = [
        s for s in offline_job.get("steps", [])
        if str(s.get("uses", "")).startswith("actions/setup-python@")
    ]
    assert setup_steps and setup_steps[0].get("with", {}).get("cache") == "pip", (
        "offline-validation must enable pip caching on actions/setup-python"
    )
    offline_runs = "\n".join(str(s.get("run", "")) for s in offline_job.get("steps", []))
    for script in (
        "tests/test_sanity.py",
        "tests/test_eval_dataset.py",
        "tests/test_eval_scoring.py",
        "tests/test_eval_benchmark.py",
        "src/eval_benchmark.py",
    ):
        assert script in offline_runs, f"offline-validation must run {script}"
    assert any(
        str(s.get("uses", "")).startswith("actions/upload-artifact@")
        for s in offline_job.get("steps", [])
    ), "offline-validation must upload benchmark artifacts"

    live_job = jobs["live-ragas-benchmark"]
    live_if = str(live_job.get("if", ""))
    assert "workflow_dispatch" in live_if, (
        "live-ragas-benchmark must be gated on workflow_dispatch"
    )
    live_serialized = yaml.safe_dump(live_job)
    assert "secrets.GEMINI_API_KEY" in live_serialized, (
        "live-ragas-benchmark must reference secrets.GEMINI_API_KEY"
    )
    for line in raw_text.splitlines():
        if "echo" in line and "$GEMINI_API_KEY" in line:
            raise AssertionError(f"Workflow must never echo $GEMINI_API_KEY: {line}")
    assert any(
        str(s.get("uses", "")).startswith("actions/upload-artifact@")
        for s in live_job.get("steps", [])
    ), "live-ragas-benchmark must upload benchmark artifacts"
    print("      CI workflow YAML structure and security guards verified.")


if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Regression Benchmark Tests")
    print("========================================")
    try:
        test_config_constants()
        test_tracer_baseline_passes()
        test_tracer_regression_fails()
        test_thresholds_override_and_validation()
        test_modes_filtering_and_unknown_mode()
        test_relative_drop_regression_fails()
        test_valid_ratio_gating()
        test_cli_bounds_and_floor_only_baseline()
        test_live_gating_and_secret_redaction()
        test_ci_workflow_yaml()
        print("\nAll regression benchmark tests passed successfully!")
    except Exception as exc:
        print(f"\nRegression benchmark test failed: {exc}")
        sys.exit(1)
