---
status: testing
phase: 04-regression-benchmarking
source:
  - 04-01-SUMMARY.md
  - 04-02-SUMMARY.md
started: 2026-12-09T00:04:00+05:30
updated: 2026-12-09T00:04:00+05:30
---

## Current Test
<!-- OVERWRITE each test - shows where we are -->

number: 5
name: README.md Evaluation & Regression Benchmarking documentation and GEMINI.md-mandated SRS.md + CHANGELOG.md sync
expected: |
  README.md includes the "Evaluation & Regression Benchmarking" section (threshold rules, CLI usage, and CI/CD workflow instructions) and updated Project Structure; SRS.md reflects v0.5.0 with FR-11 Implemented, src/eval_benchmark.py module boundary, and Phase 4 summary; CHANGELOG.md contains a dated Phase 4 entry under Unreleased. (4 automated deliverables already verified passing.)
awaiting: user response

## Tests

### 1. Centralized Phase 4 per-mode thresholds, max regression delta, min valid ratio, and baseline/benchmark paths in src/config.py
expected: Centralized Phase 4 per-mode thresholds, max regression delta, min valid ratio, and baseline/benchmark paths in src/config.py
result: pass
source: automated
coverage_id: D1

### 2. Regression benchmark harness and CLI (src/eval_benchmark.py) enforcing floors, delta, and valid_ratio with atomic strict-JSON and 7-column Markdown output
expected: Regression benchmark harness and CLI (src/eval_benchmark.py) enforcing floors, delta, and valid_ratio with atomic strict-JSON and 7-column Markdown output
result: pass
source: automated
coverage_id: D2

### 3. GitHub Actions CI workflow (.github/workflows/eval_ci.yml) and structural YAML/security test (test_ci_workflow_yaml)
expected: GitHub Actions CI workflow (.github/workflows/eval_ci.yml) and structural YAML/security test (test_ci_workflow_yaml)
result: pass
source: automated
coverage_id: D1

### 4. Tracked Phase 4 PQC benchmark baseline JSON and Markdown reports recording 12/12 PASS verdict
expected: Tracked Phase 4 PQC benchmark baseline JSON and Markdown reports recording 12/12 PASS verdict
result: pass
source: automated
coverage_id: D2

### 5. README.md Evaluation & Regression Benchmarking documentation and GEMINI.md-mandated SRS.md + CHANGELOG.md sync
expected: README.md includes the "Evaluation & Regression Benchmarking" section (threshold rules, CLI usage, and CI/CD workflow instructions) and updated Project Structure; SRS.md reflects v0.5.0 with FR-11 Implemented, src/eval_benchmark.py module boundary, and Phase 4 summary; CHANGELOG.md contains a dated Phase 4 entry under Unreleased.
result: [pending]

## Summary

total: 5
passed: 4
issues: 0
pending: 1
skipped: 0
blocked: 0

## Gaps

[none yet]
