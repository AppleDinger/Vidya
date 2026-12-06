# Phase 3: Automated Scoring Suite - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-07
**Phase:** 03-Automated Scoring Suite
**Areas discussed:** RAGAS Judge & Dependencies, Vectorstore & Mode Execution, Diagnostic Artifacts & Reports, CLI Ergonomics & Partial Failures

---

## RAGAS Judge & Dependencies

### Q1: Metric computation approach
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Official ragas library | Add ragas to requirements.txt, wrapping Vidya's Gemini LLM and embeddings via LangChain adapters for industry-standard Faithfulness, Answer Relevance, Context Recall, and Context Precision formulas. | ✓ |
| Zero-dependency custom Gemini judges | Implement custom structured-output Pydantic evaluators in src/ without adding ragas, keeping dependencies minimal. | |
| You decide | Let the planner/researcher choose based on ragas compatibility with Python 3.13 + langchain 1.4.7 in venv. | |

**User's choice:** Official `ragas` library.

### Q2: Judge concurrency and rate-limit pacing
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Sequential / low-concurrency pacing | Configure ragas RunConfig(max_workers=1) and reuse Vidya's rate-limit retry/delay patterns (e.g., request delay + exponential backoff on 429/503) to avoid Free Tier quota exhaustion. | ✓ |
| Moderate parallel workers | Use RunConfig(max_workers=4) with retries for faster runs, assuming paid/higher-RPM Gemini quota. | |
| Configurable CLI default (max_workers=1) with --max-workers override | Safe sequential default for Free Tier, tunable via flag. | |

**User's choice:** Sequential / low-concurrency pacing (`RunConfig(max_workers=1)` + retry/delay patterns).

### Q3: Judge LLM & embedding models
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Same config defaults with quota fallback | Use DEFAULT_LLM_MODEL (gemini-2.5-flash, temperature=0.0) and DEFAULT_EMBEDDING_MODEL from src/config.py, with optional --judge-model override and AVAILABLE_LLM_MODELS fallback on 429/503. | ✓ |
| Strictly fixed single model | Always use DEFAULT_LLM_MODEL without fallback so judge scores never mix models mid-run. | |
| Separate dedicated judge model | Default the judge to a distinct model (e.g., gemini-3-flash-preview) to separate judge quota from RAG chain quota. | |

**User's choice:** Same config defaults with `--judge-model` override and `AVAILABLE_LLM_MODELS` quota fallback.

### Q4: Reference alignment & offline test strategy
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Reference-grounded RAGAS metrics + offline mocked tests | Use the 4 reference-compatible metrics (Faithfulness, AnswerRelevancy, ContextRecall, ContextPrecision using Phase 2 user_input/reference/reference_contexts) and verify scoring/aggregation offline in tests/ via mocked evaluate/LLM stubs. | ✓ |
| Reference-free Context Precision | Compute ContextPrecision without ground-truth reference (LLM-only judgment against response) even though Phase 2 generated references. | |
| You decide | Let the researcher/planner pick the exact RAGAS v0.2+ metric classes matching to_ragas_records() fields and offline test coverage. | |

**User's choice:** Reference-grounded RAGAS metrics + offline mocked tests.

---

## Vectorstore & Mode Execution

### Q1: Evaluation vectorstore isolation
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Isolated evaluation index from source PDF | Auto-build/reuse a dedicated eval ChromaDB index from the dataset's source PDF (separate from data/chroma_db/) via src/ingestion.py so scoring is reproducible and never pollutes or depends on UI uploads, with optional --chroma-dir override. | ✓ |
| Reuse live data/chroma_db/ directly | Evaluate against the existing UI vectorstore in data/chroma_db/, failing if the target PDF hasn't been ingested yet. | |
| Ephemeral per-run temp vectorstore | Always ingest into a temporary directory per run and delete it afterward (no persistent eval cache). | |

**User's choice:** Isolated evaluation index from source PDF with optional `--chroma-dir` override.

### Q2: Default retrieval mode matrix
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) All 3 modes by default with --modes filter | Run dense_only (use_hybrid=False, use_reranker=False), hybrid_rrf (use_hybrid=True, use_reranker=False), and hybrid_reranked (use_hybrid=True, use_reranker=True) in one comparison pass by default, with --modes to run a subset. | ✓ |
| Production mode only by default | Default to hybrid_reranked only, requiring --compare-modes to run all three. | |
| You decide | Let the planner pick the default mode list based on Free Tier API quota ergonomics. | |

**User's choice:** All 3 modes by default (`dense_only`, `hybrid_rrf`, `hybrid_reranked`) with `--modes` filter.

### Q3: Pipeline invocation & manifest parameters
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Execute full build_rag_chain() using manifest PDF/chunk params | Invoke Vidya's actual build_rag_chain() (single-turn chat_history=[]) and read source_pdf/chunk_size/chunk_overlap from the dataset .meta.json when available, with CLI overrides (--k, --pdf). | ✓ |
| Decouple retriever + synthesis calls | Call build_hybrid_retriever() and QA_PROMPT directly to bypass create_history_aware_retriever overhead. | |
| Always use static config.py defaults | Ignore dataset .meta.json chunk params and always index with DEFAULT_CHUNK_SIZE/DEFAULT_CHUNK_OVERLAP. | |

**User's choice:** Execute full `build_rag_chain()` using manifest PDF/chunk params.

### Q4: Isolated index caching lifecycle
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Cached isolated eval index (data/eval_chroma_db/) | Persist per-PDF/chunk-config index under data/eval_chroma_db/ (gitignored) so repeated mode runs don't burn embedding quota, with --rebuild-index to force re-ingestion. | ✓ |
| Delete after multi-mode run | Build once per CLI invocation in a temp directory, share across all selected modes in that run, and delete on exit. | |
| You decide | Let the planner pick the cleanest cache/temp strategy matching Windows ChromaDB SQLite locking constraints. | |

**User's choice:** Cached isolated eval index (`data/eval_chroma_db/`, gitignored) with `--rebuild-index`.

---

## Diagnostic Artifacts & Reports

### Q1: Output directory & file formats
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) JSON report + Markdown comparison summary in data/eval_results/ | Write structured JSON (aggregates, per-mode scores, per-sample diagnostics) for Phase 4 consumption plus a readable Markdown report table under EVAL_RESULTS_DIR (data/eval_results/). | ✓ |
| JSON only in data/eval_results/ | Persist structured JSON only and print the comparison summary table to terminal stdout. | |
| Timestamped run folders | Create a new timestamped subfolder per run (e.g., data/eval_results/2026-12-07_0200/) instead of overwriting latest stem files. | |

**User's choice:** JSON report + Markdown comparison summary in `data/eval_results/`.

### Q2: Per-sample diagnostic granularity
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Full audit payload per sample | Include sample_id, question_type, user_input, generated_answer, reference, retrieved chunk lineage (page, chunk_index, relevance_score), all 4 metric scores, latency_ms, and any sample error. | ✓ |
| Lightweight score-only records | Store only sample_id, question_type, the 4 metric scores, and error status to keep JSON compact. | |
| You decide | Let the planner design the diagnostic schema balancing auditability for debugging with Phase 4 JSON needs. | |

**User's choice:** Full audit payload per sample.

### Q3: Aggregate summaries & breakdowns
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Mode comparison + question_type breakdown + lowest-scoring flags | Aggregate mean/min/max per mode, deltas vs. dense_only baseline, per-question_type sub-scores, and highlight the lowest-scoring samples in the Markdown summary. | ✓ |
| Mode-level averages only | Report only the overall mean of the 4 metrics per retrieval mode in the comparison table. | |
| You decide | Let the planner structure the summary aggregations needed by Phase 4 and human inspection. | |

**User's choice:** Mode comparison + `question_type` breakdown + baseline deltas + lowest-scoring flags.

### Q4: Git tracking policy for eval results
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Track baseline PQC results, keep ad-hoc runs local or selectable | Commit the validated baseline report for Partially_Hybrid_PQC_Auth (no secrets, atomic writes) so Phase 4 and portfolio reviewers can inspect real scores, while supporting --output for custom local runs. | ✓ |
| Gitignore all data/eval_results/ | Treat all evaluation outputs as local build artifacts and add data/eval_results/ to .gitignore. | |
| You decide | Let the planner decide based on repo size and Phase 4 CI baseline requirements. | |

**User's choice:** Track validated baseline PQC results in git; support `--output` for custom local runs.

---

## CLI Ergonomics & Partial Failures

### Q1: Mid-run sample / metric failure handling
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Record partial errors per sample/metric and continue | Store null/error details for failed samples or NaN RAGAS metrics, compute aggregates over valid scores, and still save diagnostics so quota hits don't lose prior work. | ✓ |
| Fail fast on first sample error | Abort the entire evaluation run immediately if any sample or RAGAS metric raises/returns NaN. | |
| You decide | Let the planner define fault tolerance matching RAGAS raise_exceptions=False semantics. | |

**User's choice:** Record partial errors per sample/metric and continue.

### Q2: CLI flags & smoke-test slicing
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Full ergonomic CLI with smoke-test slicing | Support --dataset (defaulting to data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl), --max-samples, --modes, --output, --request-delay, and --rebuild-index so quick smoke runs and full evaluations work seamlessly. | ✓ |
| Minimal required-args CLI | Require --dataset explicitly and omit slicing flags (--max-samples), always evaluating the whole dataset. | |
| You decide | Let the planner mirror src/eval_dataset.py argparse conventions. | |

**User's choice:** Full ergonomic CLI with smoke-test slicing.

### Q3: Module structure & Phase 4 API boundary
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Dedicated src/eval_scoring.py with typed Pydantic models & CLI | Mirror src/eval_dataset.py with reusable typed functions (run_evaluation, score_mode, save_eval_report) for Phase 4 and main(argv) CLI, plus offline tests/test_eval_scoring.py. | ✓ |
| CLI-only script under scripts/ or tests/ | Put the scoring script outside src/ so Phase 4 shells out to it rather than importing Python functions. | |
| You decide | Let the planner structure the module layout per ARCHITECTURE.md DAG rules. | |

**User's choice:** Dedicated `src/eval_scoring.py` with typed Pydantic models, reusable Python APIs, `main(argv)` CLI, and offline `tests/test_eval_scoring.py`.

### Q4: Exit codes & live validation scope
| Option | Description | Selected |
|--------|-------------|----------|
| (Recommended) Exit non-zero only if zero valid scores or pre-flight fails; run live PQC validation in Phase 3 | Fail fast (exit 1) on missing API key/dataset/all-failed run, exit 0 when diagnostics are produced (Phase 4 handles metric threshold gates), and run a live PQC scoring pass during Phase 3 verification. | ✓ |
| Exit non-zero on any single sample error | Treat any sample failure as CLI exit 1 even when partial diagnostics are written. | |
| Offline tests only in Phase 3, defer live PQC scoring to manual run | Only run mocked offline unit tests in Phase 3 without executing live Gemini RAGAS scoring. | |

**User's choice:** Exit non-zero only on pre-flight failure or 0 valid scores; run live PQC scoring validation in Phase 3.

---

## the agent's Discretion

- Exact `ragas` version pin compatible with Python 3.13 and `langchain` `1.4.7`
- Internal Pydantic model field names beyond required lineage/scores, Markdown table styling, and exact default output filenames under `data/eval_results/`

## Deferred Ideas

- Phase 4 (`EVAL-05`, `EVAL-06`): Configurable minimum RAGAS threshold gates and CI workflow integration
- `v0.6`: Cloud deployment & Docker containerization
- `v0.7`: Portfolio demo video & showcase
