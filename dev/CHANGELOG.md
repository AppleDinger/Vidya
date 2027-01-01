# Changelog

All notable changes to **Vidya** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> **GSD Sync Policy & Naming:** This changelog and [SRS.md](SRS.md) are updated at every GSD phase and milestone (see `../GEMINI.md`). Each **Milestone (`v0.X.Y`)** groups one or more **Phases** (e.g., `v0.4.0` = Phase 1; `v0.5.0` = Phases 2–4).

---

## [Unreleased]

---

## [1.0.0] — 2027-01-02 (Phase 8 & v1.0.0 Release: Portfolio Showcase & Production Hardening)
*(Requirements `PORT-01`, `PORT-02`; live `vidyabyapd.streamlit.app` showcase & production `v1.0.0` baseline aligned with `src.__version__`)*

### Added
- **PostgreSQL Text & JSONB Sanitization (`src/ingestion.py`, `src/storage.py`, `app.py`)**:
  - Added `sanitize_text()`, `sanitize_json_value()`, `sanitize_metadata()`, `_sanitize_documents()`, and `_prepare_scoped_chunks()` in `src/ingestion.py` to strip NUL bytes (`\x00`), lone UTF-16 surrogates (`\uD800`–`\uDFFF`), and non-finite floats (`NaN`/`Inf` -> `None`) across `load_pdf()`, `chunk_documents()`, `extract_text_content()`, `generate_broad_summary_file()`, `create_or_update_vectorstore()`, `upsert_document_chunks_pgvector()`, `upsert_document_chunks_qdrant()`, and `BackgroundUploadManager`.
  - Added `_sanitize_message_payload()` and input sanitization across `InMemoryStorageRepository` and `StorageRepository` (`create_chat`, `rename_chat`, `upload_pdf_document`, `save_message`) in `src/storage.py` plus `_serialize_citations()` and the local upload fallback in `app.py`.
- **Recruiter-First Showcase & Demo Asset (`assets/demo.gif`, `README.md`)**:
  - Added `assets/demo.gif` (`720×309`, 423 frames), prominently integrated the live Streamlit Community Cloud URL (`https://vidyabyapd.streamlit.app/` Live App badge, top navigation bar, and Demo CTA), and restructured `README.md` into a demonstration-first layout placing the live link, demo GIF, demonstrated capabilities, empirical RAGAS benchmark table, Mermaid architecture, and engineering decisions above fork, local setup, and deployment instructions.
- **Regression Tests (`tests/test_pgvector_multichat.py`, `tests/test_auth_storage.py`, `tests/test_qdrant_multichat.py`, `tests/test_deploy_infra.py`, `tests/test_ui_app.py`)**:
  - Enforced PostgreSQL `22P05` (`\u0000`) rejection inside `_FakeTableQuery.execute()` and added `test_nul_bytes_and_surrogates_sanitized_for_pgvector_and_background_upload` (`test_pgvector_multichat.py`), `test_storage_sanitizes_nul_bytes_across_chats_docs_and_messages` (`test_auth_storage.py`), `test_qdrant_upsert_sanitizes_nul_bytes_and_skips_empty_chunks` (`test_qdrant_multichat.py`), `test_apptest_background_upload_push_toasts_auto_dismiss` & `test_stale_sys_modules_triggers_clean_reload_on_app_startup` (`test_ui_app.py`), and `test_readme_portfolio_showcase_links_and_live_url` (`test_deploy_infra.py`).

### Changed & Fixed
- **Unified `v1.0.0` Release Version (`app.py`, `README.md`, `dev/SRS.md`, `dev/CHANGELOG.md`, `dev/deployment.md`)**: Wired `app.py` utility badge and reproducibility footer directly to `src.__version__` (`1.0.0`), added a `v1.0.0` Release badge to `README.md`, and promoted the Phase 8 / portfolio milestone changelog & SRS baseline to `v1.0.0`.
- **Streamlit Hot-Reload `src.*` Module Refresh (`app.py`)**: Added `_ensure_fresh_src_modules()` and `_stamp_src_module_mtimes()` before `src.*` imports in `app.py` to detect stale cached modules in `sys.modules` (either missing newly added symbols such as `sanitize_metadata`, `sanitize_text`, and `_BaseQuotaMixin._sanitize_message_payload`, or updated file `mtime`s after an in-place `git pull` on Streamlit Community Cloud), reload `src.config`, `src.auth`, `src.ingestion`, `src.storage`, and `src.chain` in dependency order, and clear Streamlit caches and cached repository singletons so `app.py` startup does not crash with `ImportError`.
- **Fixed PostgreSQL `22P05` Ingestion Failure on Type3/LaTeX PDFs (`src/ingestion.py`)**: Stripping unmapped Type3 glyph `\x00` characters during `load_pdf()`, chunk preparation, and `pgvector` upsert resolves `\u0000 cannot be converted to text.` failures (verified end-to-end on `PANGU.pdf`: 19 pages, 123 chunks).
- **Auto-Dismissing Background Upload Push Toasts (`app.py`)**: Replaced persistent inline `st.success`/`st.info`/`st.error` + manual `Dismiss` banners in `_render_bg_status_body()` with a two-phase sync/render flow and `_emit_bg_upload_toast()` (`st.toast`, `duration="short"` for completion/cancel and `duration="long"` with credential redaction for errors), automatically clearing finished jobs via `BackgroundUploadManager.dismiss_job()` and styling `[data-testid="stToast"]` for Light and Dark Mode legibility.
- **Documentation & Repository Hygiene (`README.md`, `dev/SRS.md`, `dev/CHANGELOG.md`, `dev/deployment.md`, `dev/mcp.md`, `.gitignore`)**:
  - Aligned `README.md` and `dev/SRS.md` strictly with the active implementation (**Supabase Postgres + Storage + `pgvector` HNSW** in cloud mode, local **ChromaDB** for MCP/RAGAS evaluation; corrected `dev/SRS.md` limits/models to `20 MB / 20 PDFs` and `AVAILABLE_LLM_MODELS` / `AVAILABLE_EMBEDDING_MODELS`, noting Qdrant is unused in production).
  - Extracted step-by-step Streamlit Community Cloud secrets checklists, Docker Compose commands, and `mcp_config.json` snippets out of `README.md` (and removed their TOC headings) into dedicated `dev/deployment.md` and `dev/mcp.md` guides.
  - Added `.ua/` and `GEMINI.md` to `.gitignore` and removed them from the git tracking index (`git rm --cached`) while preserving local working copies.

### Verified
- `.\venv\Scripts\python.exe -m unittest discover -s tests -v`: **63/63** passed (`test_auth_storage.py` [15], `test_deploy_infra.py` [16], `test_pgvector_multichat.py` [7], `test_qdrant_multichat.py` [9], `test_ui_app.py` [16]).
- Standalone verification suites: `test_sanity.py` (`5/5`), `test_eval_dataset.py` (`9/9`), `test_eval_scoring.py` (`9/9`), `test_eval_benchmark.py` (`10/10`), and offline `PANGU.pdf` (`19` pages, `123` chunks) ingestion check passed.

---

## [0.7.0] — 2026-12-30 (Phase 7: Deployment & Production Infra)
*(Requirements `DEPLOY-01`, `DEPLOY-02`; live `share.streamlit.io` deployment verified & approved)*

### Added
- **Supabase `pgvector` Backend (`supabase/schema.sql`, `src/config.py`, `src/ingestion.py`, `src/chain.py`, `app.py`, `tests/test_pgvector_multichat.py`)**:
  - Extended `supabase/schema.sql` with `CREATE EXTENSION IF NOT EXISTS vector`, `document_chunks` (`halfvec(3072)` + `HNSW` `halfvec_cosine_ops` index), `match_document_chunks(query_embedding, filter_user_id, filter_document_ids, match_count)` RPC, RLS enablement across all 6 tables, and explicit `service_role` schema/table/sequence/function grants.
  - Added `is_pgvector_configured()` and `get_active_vector_backend()` in `src/config.py` (auto-selecting Supabase `pgvector` whenever `SUPABASE_*` is configured and `QDRANT_URL` is unset/placeholder), plus `VECTOR_BACKEND` override and optional Qdrant keys in `.env.example` & `.streamlit/secrets.toml.example`.
  - Implemented `upsert_document_chunks_pgvector()` (deterministic UUID5 IDs, 80-chunk batches, Gemini Free Tier `429 RESOURCE_EXHAUSTED` retry-delay backoff, and cancellation/progress callbacks), `delete_document_chunks_pgvector()`, `scroll_scoped_pgvector_documents()`, `_PgvectorDenseRetriever`, `build_scoped_pgvector_retriever()`, `retrieve_scoped_pgvector_chunks()`, and `pgvector_client` routing inside `build_rag_chain()`.
- **Non-Blocking Background PDF Uploads (`src/ingestion.py`, `app.py`)**: Added `BackgroundUploadManager`, `BackgroundUploadJob`, and `IngestionCancelledError` executing PDF extraction, chunking, broad summary creation, private Storage upload, and batched vector indexing on daemon threads across chat switches, paired with a live `@st.fragment(run_every=2)` workspace progress strip and rollback-safe **Cancel** (manual or Sign Out only).
- **Hardened Container Packaging (`Dockerfile`, `.dockerignore`, `docker-compose.yml`)**: Created `python:3.13-slim` `Dockerfile` installing `build-essential`, `curl`, `ca-certificates`, and `libgomp1`, running as non-root `vidya` user (`COPY --chown=vidya:vidya`), pre-caching FlashRank `ms-marco-MiniLM-L-12-v2` weights in `/tmp`, exposing port `8501`, and probing `/_stcore/health`; added `.dockerignore` excluding `.env`, `.git/`, `venv/`, `data/chroma_db/`, `data/eval_chroma_db/`, `data/uploads/`, `data/summaries/`, `.streamlit/secrets.toml`, `tests/`, and `*.pdf` while preserving `assets/` and `data/eval_*`; added `docker-compose.yml` defining `vidya` (`.env` cloud mode) plus optional `qdrant/qdrant:v1.15.1` service under `profiles: ["local-qdrant"]` with `/dev/tcp` `/readyz` healthcheck.
- **Streamlit Community Cloud Packaging (`packages.txt`, `.streamlit/secrets.toml.example`)**: Added `packages.txt` (`libgomp1` for `onnxruntime`) and placeholder-only `.streamlit/secrets.toml.example` (`AUTH_COOKIE_SECURE = "true"` for HTTPS cookies).
- **Offline Deployment & `pgvector` Suites (`tests/test_deploy_infra.py`, `tests/test_pgvector_multichat.py`)**: Added 15 offline `test_deploy_infra.py` checks (CLI/MCP isolation, `os.getenv` -> `st.secrets`, `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `packages.txt`, `.streamlit/config.toml`, secret hygiene) and 6 offline `test_pgvector_multichat.py` tests (backend routing precedence, tenant isolation, FlashRank `AttributeError` fallback, embedding alias normalization, and background upload lifecycle/cancellation).

### Changed & Fixed
- **Resilient Retrieval & Clean Text Extraction (`src/chain.py`, `src/ingestion.py`, `app.py`)**: Wrapped `FlashrankRerank` in `_get_flashrank_compressor()` + `_ResilientRerankRetriever` to fall back cleanly to Hybrid RRF results when serverless containers raise `AttributeError` (`tokenizer.enable_truncation`) or `/tmp` cache errors; added `extract_text_content()` to flatten multimodal block lists (`[{'type': 'text', ...}]`) across broad summaries, chat titles, and answers; expanded `_BROAD_SUMMARY_RE` & `QA_SYSTEM_PROMPT` Rule 2 for general/basic queries.
- **Guarded `st.secrets` Bridge, URL & Embedding Normalization (`src/config.py`, `src/auth.py`, `src/storage.py`, `src/ingestion.py`)**: Added `_get_streamlit_secret()` and `get_config_value()`, `normalize_embedding_model()` (aliasing retired `models/gemini-embedding-004` / `text-embedding-004` -> `models/gemini-embedding-001`), and `_normalize_supabase_url()` (stripping `/rest/v1/` suffixes).
- **Workspace UX & Overlay Polish (`app.py`, `.streamlit/config.toml`)**: Hardened `.streamlit/config.toml` `[server]`; added `_enter_draft_chat()` so Sign In / Sign Up opens an unpersisted draft chat window until first prompt or upload; added `uploader_nonce` immediate clear into `Sources`; added `Library` PDF deletion (`_remove_user_document_permanently()`) directly inside `Sources`; hid `[data-testid="stHeader"]` chrome/`[data-testid="stStatusWidget"]` in favor of a greyed-out `[data-test-script-state="running"]` loading overlay.
- **CI, Docs & Repo Cleanup (`.github/workflows/eval_ci.yml`, `README.md`, `dev/SRS.md`)**: Wired `test_deploy_infra.py` and `test_pgvector_multichat.py` into `offline-validation` CI, updated `README.md` for Supabase `pgvector` + Streamlit Community Cloud + Docker Compose, synced `dev/SRS.md` to `v0.7.0`, and removed stale `dev/repomix-output.xml` and `dev/todo_vidya.txt`.

### Verified
- Live `share.streamlit.io` HTTPS deployment verified & approved (Auth, Draft Chat, Supabase Storage + `pgvector` HNSW Q&A with `[Page X]` citations, Background PDF Uploads, Library removal, and greyed-out loading overlay).
- Full offline verification suite passed: `57/57` `unittest` cases across `test_auth_storage.py` (14), `test_deploy_infra.py` (15), `test_qdrant_multichat.py` (8), `test_pgvector_multichat.py` (6), and `test_ui_app.py` (14), plus `test_sanity.py` [5/5], `test_eval_dataset.py` [9/9], `test_eval_scoring.py` [9/9], and `test_eval_benchmark.py` [10/10].

---

## [0.6.0] — 2026-12-12 (Phase 6: Multi-Chat, Auth & Supabase/Qdrant Storage)
*(Requirements `AUTH-01`, `AUTH-02`, `STOR-01`, `STOR-02`, `CHAT-01`, `CHAT-02`, `VEC-01`, `VEC-02`)*

### Added
- **Custom Auth & Guest/Demo Workflow (`src/auth.py`)**: Implemented Argon2id password hashing (`argon2-cffi`), `HS256` JWT signing/verification (`PyJWT`), `HttpOnly; SameSite=Lax` cookie header builders and `st.context.cookies` reader (`read_session_token_from_cookies`), `EmailNotFoundError` distinction for Sign-In → `"Sign Up Instead →"` email pre-fill, `change_user_password` / `delete_user_account`, and one-click Guest/Demo login (`login_guest_demo`) with exact-byte `5 MB / 1 temp PDF` quota enforcement and temp-only logout cleanup (`logout_guest_session`) preserving `is_demo_seed=True` documents.
- **Supabase Postgres & Private Storage Repository (`supabase/schema.sql`, `src/storage.py`)**: Created 5-table DDL (`users`, `chats`, `documents`, `chat_documents`, `messages` with `UNIQUE(user_id, file_hash)`, `PRIMARY KEY(chat_id, document_id)`, and JSONB `citations_json`/`graph_payload` columns) and `StorageRepository` + `InMemoryStorageRepository` with SHA-256 deduplication, `{user_id}/{file_hash}.pdf` private bucket storage, `delete_user_document`, `update_user_password`, `delete_user`, and exact-byte `25 MB / 20 PDFs per user / 5 PDFs per chat` quotas.
- **Scoped Qdrant Ingestion & Hybrid Retrieval (`src/ingestion.py`, `src/chain.py`)**: Added `get_qdrant_client`, `ensure_qdrant_payload_indexes` (`KEYWORD` indexes on `metadata.user_id` and `metadata.document_id`), `ensure_qdrant_collection`, `upsert_document_chunks_qdrant` (batched 32-chunk upserts), `delete_document_chunks_qdrant`, `build_qdrant_scope_filter`, `scroll_scoped_qdrant_documents`, `build_scoped_qdrant_retriever`, and `retrieve_scoped_qdrant_chunks` enforcing mandatory `must` filters on both dense (`QdrantVectorStore`) and sparse (`BM25Retriever` via `client.scroll`) paths, empty `document_ids` (`[]`) short-circuiting, and deterministic `chunk_index` tie-breaking while preserving ChromaDB exports for `src/mcp_server.py` and `src/eval_scoring.py`. Extended `_ResilientGoogleEmbeddings` to retry both `embed_query` and `embed_documents` on transient `429`/`500`/`503`/network errors.
- **NotebookLM 3-Pane Multi-Chat UI (`app.py`)**: Wired Guest Demo & Sign-In/Sign-Up entry, sidebar multi-chat CRUD (`+ New Chat`, switcher, rename, delete) hidden cleanly on the homepage (`active_view == "home"`), sticky workspace topbar (`← Home`, `Active KB`, `Eval Metrics`, `Account`), right collapsible interactive `Sources` panel (`Sources ▾`/`▸` toggle, per-source `×` detach button, quota display, multi-PDF upload with full failed-ingestion rollback across Qdrant/ChromaDB), `Account & Settings` (`Manage Uploaded PDFs`, password change, account deletion), and `save_message` persistence with `citations_json`.
- **Offline Verification & CI (`tests/test_auth_storage.py`, `tests/test_qdrant_multichat.py`, `tests/test_ui_app.py`, `.github/workflows/eval_ci.yml`)**: Added 13 auth/storage tests, 6 in-memory Qdrant multi-chat isolation tests, and 12 `AppTest`/unit UI tests (31/31 `unittest` tests + `test_sanity.py`, `test_eval_dataset.py`, `test_eval_scoring.py`, `test_eval_benchmark.py` passing), wired into `offline-validation` CI.

---

## [Unreleased] — v0.5.0 (Phases 2–5: RAGAS Automated Evaluation Pipeline & Editorial UI)

### Phase 5: UI and UX Overhaul (`COMPLETE`) — 2026-12-25
*(Requirements `UI-01`–`UI-07`; completed browser UAT & Editorial Precision landing page polish after Phase 6 `v0.6.0`)*

#### Changed / Added (2026-12-25 Close-Out)
- **Editorial Precision Landing Page Redesign (`app.py`, `assets/Vidya_logo.svg`)**: Integrated `assets/Vidya_logo.svg` in the top utility bar alongside `[VIDYA]`, `v0.6.0` badge, and `[GitHub]`/`[Author]` links; built the two-column hero with `Plus Jakarta Sans` headline, primary `#1D4ED8` **Enter Workspace →** + outlined **Launch PQC Baseline Demo** CTAs, and clickable **Sample Grounded Query** / **Source Chunks** live demo card launching directly into the FlashRank `[Page 4]` baseline; styled the three tertiary (`#6366F1`) feature highlight cards (`tabular-nums`), moved the summary strip into the bottom **Methodology** accordion, and pinned the `12px` monospace reproducibility footer flush to the viewport bottom.
- **Auth, Upload & Contextual Prompt Polish (`src/auth.py`, `src/ingestion.py`, `src/chain.py`, `app.py`)**: Added offline RFC-style + typo-suggesting `validate_email_syntax()`, `st.form` Enter-key submission for Sign In/Sign Up, dropdown-only engine selectors (`filter_mode=None`), `EMBEDDING_DIMENSIONS` probe-skipping + 80-chunk Qdrant batching + `@st.cache_resource` client caching, `generate_broad_summary_file()` (`data/summaries/`), and `_SummaryAwareRetriever` for broad overview/summary queries (`35/35` `unittest` + `test_sanity.py` passing).

#### Added
- **Light Mode Default Theme (`.streamlit/config.toml`)**: Configured Archival Slate & Cobalt Light Mode defaults (`base="light"`, `primaryColor="#1D4ED8"`, `backgroundColor="#F9FAFB"`, `secondaryBackgroundColor="#F3F4F6"`, `textColor="#111827"`).
- **Editorial Precision Workbench (`app.py`)**:
  - Added `Inter` & `JetBrains Mono` typography (`tabular-nums`), `6px` Vernier caliper scrollbar, `2px` Cobalt top progress hairline, `2px` focus rings, `48px` Signature Top Utility Bar (`[VIDYA] v0.5.0`), Summary Strip, and `11px` monospace Reproducibility Footer (`temp=0.0`, dataset version, short git hash).
  - Implemented zero-friction baseline hydration (`load_baseline_eval_report()`, `load_baseline_benchmark_report()`, `_restore_baseline_state()`) rendering `Partially_Hybrid_PQC_Auth` RAGAS KPIs and grounded `[Page X]` Q&A within 1s offline without requiring `GEMINI_API_KEY`.
  - Added 1-click curated preset strip (`apply_preset()`: `Preset A: Hybrid PQC Overview`, `Preset B: Out-of-Scope Guardrail`, `Preset C: Retrieval Mode Comparison`, `Load Baseline Example`), `render_kpi_strip()` with `[?]` `st.popover` metric definitions, `[Copy Citation]`, `[Export JSON]` / `[Export CSV]`, `[Share URL]` (`build_shareable_query_params()` strictly excluding secrets), and collapsible `render_methodology_and_table()` 3-mode comparison table.
  - Added synchronized paired `st.slider` + monospace `st.number_input` parameter controls (`sync_paired_param()` clamping `chunk_overlap <= chunk_size - 50`) with `[Reset to Default]` (`reset_parameters_to_default()`), two-step destructive reset confirmation (`Confirm Reset` / `Cancel`) with Empty State recovery, structural skeleton placeholders (`render_skeleton_placeholder()`), HTML-escaped chunk inspector (`render_source_chunks()`), credential-redacted actionable errors (`redact_credentials()`, `format_actionable_error()`), and `Cmd/Ctrl + Enter` / `Esc` keyboard shortcuts via `st.components.v1.html(..., height=0)`.
- **Offline UI Verification & CI (`tests/test_ui_app.py`, `.github/workflows/eval_ci.yml`)**: Added 8 offline `AppTest` + unit tests covering `UI-01`–`UI-07` and wired `python tests/test_ui_app.py` into the `offline-validation` CI job.

### Phase 4: Regression Benchmarking — 2026-12-08
*(Requirements `EVAL-05`, `EVAL-06`)*

#### Added
- **Regression Benchmark Harness & CLI (`src/eval_benchmark.py`)**: Implemented Pydantic v2 `BenchmarkCheckRecord` and `BenchmarkReport` schemas, `load_eval_report()`, `load_thresholds_override()`, `evaluate_benchmark()` (enforcing per-mode floors, relative-drop regression delta, and `min_valid_ratio` gating), `render_benchmark_markdown()` (7-column comparison table + `PASS`/`FAIL` banner + `## Failed Checks`), `save_benchmark_report()` (atomic UTF-8 + `allow_nan=False`), and CLI (`--report`, `--baseline`, `--thresholds`, `--modes`, `--max-regression`, `--min-valid-ratio`, `--output`, `--live` with `is_api_key_configured()` gating and `_redact_secrets()` error sanitization).
- **Phase 4 Configuration (`src/config.py`)**: Added calibrated per-mode `DEFAULT_EVAL_THRESHOLDS` (`dense_only`, `hybrid_rrf`, `hybrid_reranked`, `default`), `DEFAULT_EVAL_MAX_REGRESSION_DELTA` (`0.05`), `DEFAULT_EVAL_MIN_VALID_RATIO` (`0.75`), `DEFAULT_EVAL_BASELINE_REPORT_PATH`, `DEFAULT_EVAL_BENCHMARK_REPORT_PATH`, and `DEFAULT_EVAL_BENCHMARK_SUMMARY_PATH`.
- **GitHub Actions CI/CD Workflow (`.github/workflows/eval_ci.yml`)**: Added `offline-validation` job (`push` to `main` and `pull_request` with `permissions: contents: read`, `pip` caching, zero secret access, all 4 offline test suites, baseline threshold check, and artifact upload) plus manual `workflow_dispatch` `live-ragas-benchmark` job with secret-presence guard (`secrets.GEMINI_API_KEY`, never echoed), PDF pre-flight check / optional `pdf_url`, and artifact upload.
- **Offline Benchmark & CI Tests (`tests/test_eval_benchmark.py`)**: Added 10 offline unit, CLI integration, and PyYAML structural tests verifying config constants, PQC baseline pass (`12/12`), floor/null-metric failures, threshold overrides, mode filtering, relative-drop regression, `min_valid_ratio` gating, CLI bounds / `--baseline none`, mocked `--live` delegation + secret redaction, and `.github/workflows/eval_ci.yml` security invariants.
- **Tracked PQC Benchmark Baseline Reports (`data/eval_results/`)**: Generated secret-free, `allow_nan=False` baseline benchmark reports (`Partially_Hybrid_PQC_Auth_benchmark_report.json` and `Partially_Hybrid_PQC_Auth_benchmark_summary.md`) recording **PASS** (`12/12` checks passed across `dense_only`, `hybrid_rrf`, and `hybrid_reranked`).
- **Documentation Sync (`README.md`, `SRS.md`)**: Added `Evaluation & Regression Benchmarking` section and updated Project Structure in `README.md`; updated `SRS.md` (`v0.5.0`, `src/eval_benchmark.py` module boundary, `FR-11` `Implemented`, `NFR-05`, and Section 5 Phase 4 `Complete`).

### Phase 3: Automated Scoring Suite — 2026-12-07 / 2026-12-08
*(Commits `5ac3c8b`..`7f5f5d5`; Requirements `EVAL-03`, `EVAL-04`)*

#### Added
- **Automated RAGAS Scoring Suite (`src/eval_scoring.py`)**: Implemented single-turn RAG evaluation (`chat_history=[]`) across 3 retrieval modes (`dense_only`, `hybrid_rrf`, `hybrid_reranked`) using `ragas==0.4.4` (`Faithfulness`, `AnswerRelevancy(strictness=1)`, `ContextRecall`, `ContextPrecision`) wrapped with `LangchainLLMWrapper` and `LangchainEmbeddingsWrapper`.
- **Isolated Evaluation Vectorstore (`src/eval_scoring.py`, `.gitignore`)**: Added `ensure_eval_vectorstore()` managing an isolated ChromaDB index in `data/eval_chroma_db/` (gitignored) with `.eval_index_meta.json` parameter reuse and `--rebuild-index` support.
- **Multi-Level Aggregations & Resilience (`src/eval_scoring.py`)**: Added per-mode `mean`/`min`/`max`/`valid_count`/`failed_count` stats, `deltas_vs_dense_only`, `by_question_type` breakdowns, `lowest_scoring_samples`, `NaN`/mid-run failure tolerance (`_sanitize_score`, `_redact_secrets`), Free Tier `429`/`500`/`503` exponential backoff, and `PerDay` `AVAILABLE_LLM_MODELS` rotation.
- **Full Scoring CLI (`src/eval_scoring.py`)**: Added `--dataset`, `--modes`, `--max-samples`, `--output`, `--request-delay`, `--judge-model`, `--k`, `--pdf`, `--chroma-dir`, and `--rebuild-index` flags with sibling `.meta.json` manifest loading.
- **Phase 3 Configuration (`src/config.py`)**: Added `EVAL_RESULTS_DIR`, `EVAL_CHROMA_DIR`, `DEFAULT_EVAL_DATASET_PATH`, `DEFAULT_EVAL_MAX_WORKERS=1`, `DEFAULT_EVAL_RAGAS_TIMEOUT`, `DEFAULT_EVAL_RAGAS_MAX_RETRIES`, `DEFAULT_EVAL_RAGAS_MAX_WAIT`, and `EVAL_RETRIEVAL_MODES`.
- **Dependencies (`requirements.txt`)**: Human-verified and pinned `ragas>=0.4.0,<0.5.0` (`0.4.4`).
- **Offline Scoring Tests (`tests/test_eval_scoring.py`)**: Added 9 offline unit and mocked integration tests covering config/gitignore, pre-flight API key gating, single-mode tracer, RAGAS imports, 3-mode comparison/aggregations, `NaN`/error resilience, rate-limit retry/fallback, vectorstore cache/rebuild, and CLI validation.
- **Live PQC Baseline Reports (`data/eval_results/`)**: Generated secret-free, `allow_nan=False` 12-sample 3-mode baseline reports (`Partially_Hybrid_PQC_Auth_eval_report.json` and `Partially_Hybrid_PQC_Auth_eval_summary.md`):
  - `dense_only`: Faithfulness `0.9167`, Answer Relevancy `0.7918`, Context Recall `0.8333`, Context Precision `0.6181` (48/48 valid)
  - `hybrid_rrf`: Faithfulness `1.0000` (`+0.0833`), Answer Relevancy `0.8646` (`+0.0728`), Context Recall `0.9167` (`+0.0833`), Context Precision `0.7060` (`+0.0880`) (48/48 valid)
  - `hybrid_reranked`: Faithfulness `0.9722` (`+0.0556`), Answer Relevancy `0.8794` (`+0.0877`), Context Recall `0.9545` (`+0.1212`), Context Precision `0.7955` (`+0.1774`) (45/48 valid)
- **Phase 3 Governance & Verification (`.planning/phases/03-automated-scoring-suite/`)**: Completed verification (`03-VERIFICATION.md`, 11/11 must-haves), UAT (`03-UAT.md`, 8/8 passed), API coverage matrix (`03-COVERAGE.md`, 9 capabilities), ASVS L1 security audit (`03-SECURITY.md`, 7/7 threats closed), and Nyquist validation (`03-VALIDATION.md`).

### Phase 2: Synthetic QA Dataset Generation — 2026-12-07
*(Commits up to `7088ec3`; Requirements `EVAL-01`, `EVAL-02`)*

#### Added
- **Synthetic QA Dataset Generator (`src/eval_dataset.py`)**: Implemented deterministic page-stratified and proximate multi-context chunk sampling (`max_chunk_gap <= 2`) with bibliography/low-signal filtering, structured Gemini synthesis (`temperature=0.0`, `ChatGoogleGenerativeAI.with_structured_output`), `to_ragas_records()` projection, and atomic UTF-8 JSONL + `.meta.json` persistence (`_atomic_write_text`).
- **Rate-Limit Resilience (`src/eval_dataset.py`)**: Added sequential inter-request pacing, bounded exponential backoff on transient `429`/`500`/`503` errors, and immediate model rotation across `AVAILABLE_LLM_MODELS` on `PerDay`/`RequestsPerDay` quota exhaustion.
- **Phase 2 Configuration (`src/config.py`)**: Added `EVAL_DATASETS_DIR` and `DEFAULT_EVAL_*` generation/rate-limit defaults.
- **Offline Dataset Tests (`tests/test_eval_dataset.py`)**: Added 9 offline tests covering config defaults, API key gating, end-to-end tracer, `to_ragas_records()` projection, deterministic sampling, bibliography filtering, retry/rotation, atomic writes/secret hygiene, and proximity guards.
- **Baseline PQC Evaluation Dataset (`data/eval_datasets/`)**: Generated and committed `Partially_Hybrid_PQC_Auth_qa.jsonl` and `.meta.json` (12 validated samples with 1-indexed page/chunk lineage).
- **Phase 2 Governance & Verification (`.planning/phases/02-synthetic-qa-dataset-generation/`)**: Completed verification (`02-VERIFICATION.md`), UAT (`02-UAT.md`), security audit (`02-SECURITY.md`), and Nyquist validation (`02-VALIDATION.md`).

### Planned (Upcoming in `v0.7.0`+)
- **`v0.7.0` (Phase 7) — Deployment & Production Infra (`DEPLOY-01`, `DEPLOY-02`)**: Streamlit Community Cloud deployment with encrypted secrets, `Dockerfile`, and `docker-compose.yml` (shifted from `v0.6.0`).
- **`v0.8.0` (Phase 8) — Portfolio Demonstration Asset (`PORT-01`, `PORT-02`)**: Recorded interactive walkthrough and recruiter showcase (shifted from `v0.7.0`).

---

## [0.4.0] (Phase 1: Hybrid Search & Retrieval Augmentation) — 2026-11-30

### Added
- **Hybrid Lexical + Semantic Retrieval (`src/chain.py`)**: Implemented `build_hybrid_retriever()` combining dense `ChromaDB` vector similarity with sparse `BM25Retriever` (`rank_bm25`) using **Reciprocal Rank Fusion (RRF)** via `EnsembleRetriever`.
- **FlashRank Cross-Encoder Reranking (`src/chain.py`)**: Added second-stage reranking via `ContextualCompressionRetriever` + `FlashrankRerank` (`ms-marco-MiniLM-L-12-v2`) to refine fused candidates down to Top-N chunks with `relevance_score` metadata.
- **Persistent Corpus Reconstruction (`src/ingestion.py`)**: Added `get_all_documents_from_vectorstore()` to rebuild BM25 indices directly from persisted ChromaDB chunks across sessions and inside the MCP server without re-uploading PDFs.
- **Rate-Limit & Transient Error Resilience (`src/ingestion.py`)**:
  - Batched `create_or_update_vectorstore()` (`batch_size=80`) with automatic `429 RESOURCE_EXHAUSTED` backoff so multi-page PDFs (>100 chunks) ingest reliably under Gemini API Free Tier RPM limits.
  - Added `_ResilientGoogleEmbeddings` with exponential backoff and fresh client retry for transient `500 INTERNAL` / `429` `embed_query` errors.
- **Hybrid Controls & Score Inspector (`app.py`)**: Added sidebar toggles for Hybrid Search (BM25 + RRF) and FlashRank Reranker, a Dense vs. Sparse RRF weight slider, extracted `render_source_chunks()`, and surfaced `Rerank Score` badges in the collapsible source inspector.
- **Hybrid Unit Tests (`tests/test_sanity.py`)**: Added `test_hybrid_retriever_rrf()` verifying BM25 + RRF exact technical term ranking offline.
- **Sample Verification Corpus (`assets/Partially_Hybrid_PQC_Auth.pdf`)**: Empirically verified 20-page (165-chunk) ingestion, `[Page X]` citations, multi-turn history reformulation, zero-hallucination fallback, and live MCP tool responses.

### Changed
- **Model & Embedding Migration (`src/config.py`, `app.py`, `.env.example`)**:
  - Updated default LLM from `gemini-1.5-pro` to `gemini-2.5-flash` (with `gemini-2.5-flash`, `gemini-3.1-pro-preview`, and `gemini-2.5-flash-lite` in the UI selector).
  - Updated default embedding model from `models/text-embedding-004` to `models/gemini-embedding-001`.
  - Added `_LEGACY_LLM_ALIASES` and `_LEGACY_EMBEDDING_ALIASES` in `src/config.py` to automatically upgrade deprecated `.env` model entries.
- **MCP Server Upgrade (`src/mcp_server.py`)**: Updated `search_documents(query, k=4, use_hybrid=True, use_reranker=True)` to use `build_hybrid_retriever()` and display `Rerank Score` (handling `numpy.float32` via `float()`).
- **Dependencies (`requirements.txt`)**: Added `rank_bm25>=0.2.2` and `flashrank>=0.2.9`.
- **Documentation Sync (`README.md`, `AGENTS.md`, `PROGRESS.md`)**: Replaced remaining OpenAI references with Google Gemini 2.5 + `models/gemini-embedding-001`, updated the Mermaid architecture diagram for Hybrid RAG, documented FastMCP integration, and marked Phase 1 tasks as complete.

---

## [0.3.0] — 2026-10-25 (Commit `d53aee4`)

### Added
- **Google Gemini Stack (`src/config.py`, `src/ingestion.py`, `src/chain.py`, `requirements.txt`)**: Integrated `langchain-google-genai` with dual support for `GEMINI_API_KEY` and `GOOGLE_API_KEY`, plus `is_api_key_configured()` and `get_active_api_key()` helpers.
- **Dynamic Model Selector (`app.py`)**: Added sidebar model switching (`gemini-1.5-pro`, `gemini-1.5-flash`, `gemini-2.0-flash`) and system diagnostics telemetry.
- **Cross-Version Compatibility (`src/mcp_server.py`, `src/chain.py`)**:
  - Added `FastMCP` / `MCPServer` import fallback in `src/mcp_server.py` supporting both `mcp` 1.x and 2.x.
  - Added `langchain.chains` / `langchain_classic.chains` import fallback in `src/chain.py`.
- **Agentic Workflow Infrastructure (`.agents/`)**: Added GSD agent definitions (`gsd-planner`, `gsd-executor`, `gsd-verifier`, `gsd-debugger`, `gsd-researcher`) and skill playbooks.

### Changed
- **Migrated from OpenAI to Google Gemini**: Replaced `ChatOpenAI` / `OpenAIEmbeddings` with `ChatGoogleGenerativeAI` and `GoogleGenerativeAIEmbeddings`.
- **Updated Templates & Docs**: Updated `.env.example`, `mcp_config.json.example`, `AGENTS.md`, `PROGRESS.md`, `README.md`, and `test_sanity.py` for Gemini configuration.

---

## [0.2.0] — 2026-10-24 (Commit `db7647b`, `81291dd`)

### Added
- **Model Context Protocol Server (`src/mcp_server.py`)**: Exposed Vidya's persistent ChromaDB knowledge base via `FastMCP` (`Vidya-Document-Intelligence`) with `search_documents` and `list_indexed_documents` tools over stdio.
- **MCP Client Template (`mcp_config.json.example`)**: Added ready-to-use JSON configuration for Cursor and Claude Desktop.
- **Engineering Governance (`AGENTS.md`, `PROGRESS.md`, `LICENSE.md`)**: Added architectural boundary rules, roadmap tracking, and GNU AGPL v3 license (`81291dd`).
- **MCP Verification (`test_sanity.py`)**: Added `test_mcp_server()` to validate server initialization and empty-store handling.
- **Dependencies (`requirements.txt`)**: Added `mcp[cli]`.

---

## [0.1.0] — 2026-10-24 (Commit `e23191d`)

### Added
- **Initial RAG Platform Scaffolding**: Created `src/config.py`, `src/ingestion.py`, `src/chain.py`, `app.py`, `requirements.txt`, `.env.example`, `.gitignore`, and `README.md`.
- **PDF Ingestion & Chunking (`src/ingestion.py`)**: Implemented `PyPDFLoader` with 1-indexed page normalization and `RecursiveCharacterTextSplitter` (`chunk_size=1000`, `chunk_overlap=200`) persisted to `ChromaDB`.
- **Grounded Conversational Chain (`src/chain.py`)**: Implemented history-aware query reformulation (`create_history_aware_retriever`), deterministic prompting (`temperature=0.0`), `[Page X]` citation rules, and explicit fallback when context is absent.
- **Streamlit UI (`app.py`)**: Built chat interface with PDF upload, hyperparameter sliders, and collapsible chunk inspectability expanders.
- **Sanity Suite (`test_sanity.py`)**: Added initial offline tests for imports, chunking metadata, and prompt guardrails.
