# Vidya — Document Intelligence & Grounded Hybrid RAG

[![Live App](https://img.shields.io/badge/Live%20App-vidyabyapd.streamlit.app-FF4B4B.svg)](https://vidyabyapd.streamlit.app/)
[![Release](https://img.shields.io/badge/Release-v1.0.0-1D4ED8.svg)](dev/CHANGELOG.md)
[![Python 3.10–3.13](https://img.shields.io/badge/Python-3.10--3.13-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.35%2B-FF4B4B.svg)](https://streamlit.io/)
[![LangChain](https://img.shields.io/badge/LangChain-1.x-green.svg)](https://www.langchain.com/)
[![Supabase pgvector](https://img.shields.io/badge/Supabase-Postgres%20%2B%20pgvector-3ECF8E.svg)](https://supabase.com/)
[![Google Gemini](https://img.shields.io/badge/Google%20Gemini-2.5%20Flash%20%7C%20Embedding--001-4285F4.svg)](https://aistudio.google.com/)
[![MCP](https://img.shields.io/badge/MCP-FastMCP%20Server-8A2BE2.svg)](https://modelcontextprotocol.io/)

**Vidya** is a production-hardened, multi-tenant **Retrieval-Augmented Generation (RAG)** and **Model Context Protocol (MCP)** platform. It turns complex technical PDFs into a multi-chat workspace backed by **Supabase Storage + Postgres `pgvector` (`halfvec(3072)` HNSW), Hybrid BM25 + Dense RRF retrieval, resilient FlashRank reranking, verifiable `[Page X]` citations, and automated RAGAS regression benchmarking**.

[Live App](https://vidyabyapd.streamlit.app/) · [Demo](#demo) · [Capabilities](#what-vidya-demonstrates) · [RAGAS Results](#empirical-ragas-benchmark-results) · [Architecture](#system-architecture) · [Engineering Decisions](#key-engineering-decisions) · [Fork & Setup](#quickstart-fork--local-setup)

---

## Demo

<p align="center">
  <strong>Try Live:</strong> <a href="https://vidyabyapd.streamlit.app/">vidyabyapd.streamlit.app</a> — 1-click Guest Demo pre-loaded with technical PDFs (no sign-up required)
</p>

<p align="center">
  <img src="assets/demo.gif" alt="Vidya Document Intelligence &amp; Grounded Hybrid RAG Demo" width="760" />
</p>

<p align="center">
  <em>Editorial 3-pane workspace: Guest Demo &amp; multi-chat workspace, non-blocking background PDF indexing, grounded Q&amp;A with inline <code>[Page X]</code> citations, and collapsible FlashRank source chunk auditing.</em>
</p>

---

## What Vidya Demonstrates

- **Zero-Hallucination Grounding & Auditable Citations:** Strictly runs at `temperature=0.0`, requires inline `[Page X]` citations, surfaces raw source snippets + FlashRank scores in a collapsible chunk inspector, and emits an explicit refusal fallback when context is insufficient.
- **Multi-Tenant Auth, Deduplication & Isolation:** Custom Argon2id password hashing + `HS256` `HttpOnly` JWT sessions + 1-click Guest Demo; SHA-256 deduplicated private PDF storage (`{user_id}/{file_hash}.pdf`); and mandatory `(user_id, document_id)` filtering on both dense (`match_document_chunks` `pgvector` RPC) and sparse (`BM25`) retrieval paths.
- **Two-Stage Hybrid Retrieval + Resilient Reranking:** Fuses `models/gemini-embedding-001` semantic search with `BM25` exact-term retrieval via **Reciprocal Rank Fusion (RRF)**, followed by `FlashRank` cross-encoder reranking with automatic RRF fallback in constrained serverless runtimes.
- **Non-Blocking Background Ingestion:** Daemon worker threads (`BackgroundUploadManager`) handle PDF extraction (stripping NUL bytes & lone surrogates for Postgres safety), broad summary generation, private storage upload, and batched embeddings across chat switches with rollback-safe cancellation and auto-dismissing `st.toast` notifications.
- **Automated RAGAS Evaluation & Agent MCP Server:** Tracks retrieval quality across `dense_only`, `hybrid_rrf`, and `hybrid_reranked` modes in CI, and exposes `search_documents` / `list_indexed_documents` over stdio (`FastMCP`) to external coding agents like Cursor and Claude Desktop.

---

## Empirical RAGAS Benchmark Results

Evaluated on `assets/Partially_Hybrid_PQC_Auth.pdf` (`n=12` synthetic QA pairs, `gemini-2.5-flash` judge, `models/gemini-embedding-001`, `k=4`) — **12/12 benchmark checks PASS**:

| Retrieval Mode | Faithfulness | Answer Relevancy | Context Recall | Context Precision | Δ Context Precision vs. Dense |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `dense_only` | 0.9167 | 0.7918 | 0.8333 | 0.6181 | — |
| `hybrid_rrf` | **1.0000** | 0.8646 | 0.9167 | 0.7060 | `+0.0880` |
| `hybrid_reranked` | 0.9722 | **0.8794** | **0.9545** | **0.7955** | **`+0.1774` (+28.7%)** |

> Full threshold policies, CLI flags, and GitHub Actions CI details are documented below in [Evaluation & Regression Benchmarking](#evaluation--regression-benchmarking).

---

## System Architecture

```mermaid
flowchart TD
    subgraph Ingestion["1. Async Document Ingestion & Multi-Tenant Storage"]
        PDF["Uploaded PDF(s) (<= 20 MB user / <= 5 MB guest)"] --> Loader["PyPDFLoader + NUL/Surrogate Sanitizer\n(1-Indexed Physical Pages)"]
        Loader --> Splitter["RecursiveCharacterTextSplitter\n(chunk_size=1000, overlap=200)"]
        Splitter --> Summary["Broad Summary File Generator\n(doc_type=broad_summary)"]
        PDF --> Bucket[("Supabase Private Storage\n({user_id}/{file_hash}.pdf)")]
        Summary --> Embedder["Google models/gemini-embedding-001\n(3072-dim + 429 backoff)"]
        Splitter --> Embedder
        Embedder --> VectorDB[("Supabase pgvector (halfvec(3072) HNSW)\n+ Local ChromaDB (MCP / RAGAS Eval)")]
    end

    subgraph Retrieval["2. Scoped Hybrid Retrieval & Resilient Reranking"]
        UserQuery["User / Agent Query"] --> History["Per-Chat Postgres History"]
        History --> Reformulator["History-Aware Query Reformulator\n(Gemini 2.5 Flash)"]
        Reformulator --> Standalone["Standalone Search Query"]
        Standalone --> Dense["Scoped Dense Search\n(match_document_chunks RPC)"]
        VectorDB --> Dense
        VectorDB -->|"Scoped Chat Chunks"| BM25["Sparse Lexical Search (BM25)"]
        Standalone --> BM25
        Dense --> RRF["Reciprocal Rank Fusion\n(EnsembleRetriever 0.5 / 0.5)"]
        BM25 --> RRF
        RRF --> Reranker["Resilient FlashRank Reranker\n(ms-marco-MiniLM-L-12-v2 -> RRF fallback)"]
    end

    subgraph Generation["3. Factual Synthesis & MCP Interoperability"]
        Reranker --> Guardrails["Strict Anti-Hallucination Prompt"]
        UserQuery --> Guardrails
        Guardrails --> LLM["Google Gemini 2.5 (temperature=0.0)"]
        LLM --> Output["Grounded Response with [Page X] Citations"]
        Output --> UI["Editorial Precision 3-Pane UI + Auto-Dismissing Toast Alerts"]
        Reranker --> UI
        Reranker --> MCP["FastMCP Server (src/mcp_server.py)\nsearch_documents | list_indexed_documents"]
    end
```

---

## Key Engineering Decisions

| Dimension | Implementation | Technical Justification |
| :--- | :--- | :--- |
| **Chunking Strategy** | `RecursiveCharacterTextSplitter` (`size=1000`, `overlap=200`) | Splits along `\n\n`, `\n`, spaces, and characters to preserve paragraph semantics while preventing context loss across chunk seams. |
| **Embeddings** | Google `models/gemini-embedding-001` (`normalize_embedding_model`) | 3072-dim semantic representations with automatic legacy alias upgrade (`text-embedding-004`, `gemini-embedding-004`) and Free Tier `429` backoff. |
| **Multi-Tenant Vector Store** | **Supabase `pgvector` (`halfvec(3072)` HNSW)** + local **ChromaDB** | Zero-extra-vendor cloud persistence in Postgres with `halfvec(3072)` HNSW indexing, RLS + `service_role` grants, and mandatory `(user_id, document_id)` scoping across all chats; ChromaDB supports local MCP & RAGAS evaluation. |
| **Hybrid Search (RRF)** | Scoped Dense (`match_document_chunks` RPC) + `BM25Retriever` via `EnsembleRetriever` | Combines semantic similarity with exact lexical/acronym matching (critical for technical terms, RFCs, and equations) using Reciprocal Rank Fusion. |
| **Second-Stage Reranker** | `_ResilientRerankRetriever` (`FlashRank` `ms-marco-MiniLM-L-12-v2`) | Cross-encoder reranks fused candidates down to Top-N=4 and degrades cleanly to Hybrid RRF order if FlashRank ONNX/tokenizer fails in serverless PaaS environments. |
| **Background Ingestion & Hygiene** | `BackgroundUploadManager`, `sanitize_text`/`sanitize_json_value`, `@st.fragment(run_every=2)`, `st.toast` | Daemon threads run PDF extraction, NUL-byte/surrogate sanitization (preventing PostgreSQL `22P05` errors on Type3/LaTeX PDFs), summarization, and batched embeddings across chat switches with rollback and auto-dismissing push alerts. |
| **Inference Model** | `gemini-2.5-flash` (`temperature=0.0`, automatic 429/503 fallback) | Zero temperature enforces deterministic, non-creative synthesis tethered strictly to retrieved chunks. |
| **Hallucination Safeguards** | Negative constraint prompting + strict fallback | Explicit system mandate: If context is insufficient, respond with *"I cannot find this information in the uploaded document(s)."* |
| **MCP Interoperability** | `FastMCP` / `MCPServer` (`src/mcp_server.py`) | Exposes `search_documents` and `list_indexed_documents` over stdio so Cursor, Claude Desktop, and coding agents can query Vidya's local ChromaDB store directly. |
| **Inspectability** | Collapsible UI Chunk Inspector | Displays HTML-escaped text snippets, 1-indexed page numbers, chunk indices, and FlashRank relevance scores for instant auditing. |

---

## Highlights & Technical Summary

- **Architected "Vidya"**, a multi-tenant conversational RAG & MCP platform integrating **LangChain**, **Google Gemini 2.5**, **Supabase Postgres (`pgvector` + private Storage)**, and **ChromaDB** (for local MCP & RAGAS evaluation) for verifiable PDF document intelligence.
- **Improved Context Precision by `+0.177` (`0.6181 → 0.7955`, +28.7% relative) and Context Recall by `+0.121` (`0.8333 → 0.9545`, +14.5% relative)** via two-stage hybrid retrieval (`gemini-embedding-001` + `BM25` RRF + `FlashRank` cross-encoder reranking) gated by automated RAGAS CI benchmarks.
- **Eliminated hallucinations & silent multi-tenant leaks** through `temperature=0.0` synthesis, strict `[Page X]` citation enforcement, Argon2id + HS256 `HttpOnly` JWT auth, and mandatory `(user_id, document_id)` scoping across dense and sparse retrievers.
- **Exposed a standardized Model Context Protocol (MCP) server** (`FastMCP`) enabling external AI coding agents (Cursor, Claude Desktop) to search and audit indexed PDFs with page-level lineage.

---

## Quickstart, Fork & Local Setup

### 1. Prerequisites
- Python 3.10, 3.11, 3.12, or 3.13
- Google Gemini API Key ([Get an API key at Google AI Studio](https://aistudio.google.com/))

### 2. Fork / Clone Repository & Setup Virtual Environment

```bash
# Fork on GitHub or clone the repository
git clone https://github.com/AppleDinger/Vidya.git
cd Vidya

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows (cmd):
.\venv\Scripts\Activate
# macOS/Linux:
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

```bash
# Create local .env from example template
cp .env.example .env     # On Linux/macOS
copy .env.example .env   # On Windows
```

Edit `.env` and add your Gemini API key (and your Supabase credentials for multi-chat cloud persistence & `pgvector` retrieval):
```ini
GEMINI_API_KEY=your_gemini_api_key_here
```

### 5. Run Verification Tests & Launch the App

```bash
# Run offline verification suites
python tests/test_sanity.py
python -m unittest discover -s tests -p "test_*.py" -v

# Launch Streamlit Web Application
streamlit run app.py
```
Open your browser at `http://localhost:8501`.

> For Streamlit Community Cloud / Docker deployment guides see [`dev/deployment.md`](dev/deployment.md); for Cursor / Claude Desktop MCP configuration see [`dev/mcp.md`](dev/mcp.md).

---

## Evaluation & Regression Benchmarking

Vidya includes an automated RAGAS evaluation and regression-gating pipeline (`v0.5.0`, Phases 2–4) to prevent retrieval or grounding degradation across chunking, prompt, or model changes.

### Threshold & Regression Policy (`src/config.py`)
- **Calibrated Per-Mode Floors (`DEFAULT_EVAL_THRESHOLDS`):**
  - `dense_only`: `faithfulness >= 0.85`, `answer_relevancy >= 0.75`, `context_recall >= 0.75`, `context_precision >= 0.55`
  - `hybrid_rrf`: `faithfulness >= 0.90`, `answer_relevancy >= 0.80`, `context_recall >= 0.85`, `context_precision >= 0.65`
  - `hybrid_reranked`: `faithfulness >= 0.90`, `answer_relevancy >= 0.80`, `context_recall >= 0.85`, `context_precision >= 0.70`
- **Relative Regression Guard (`DEFAULT_EVAL_MAX_REGRESSION_DELTA = 0.05`):** When comparing against a baseline `EvalReport`, any drop exceeding `0.05` (`delta < -0.05`) fails the gate even if the absolute floor is met.
- **Metric Validity Ratio (`DEFAULT_EVAL_MIN_VALID_RATIO = 0.75`):** Each metric must have `valid_count / (valid_count + failed_count) >= 0.75` and a non-null `mean` so transient single-sample API skips do not mask systemic failures.
- **Tracked PQC Baseline:** `data/eval_results/Partially_Hybrid_PQC_Auth_benchmark_report.json` and `Partially_Hybrid_PQC_Auth_benchmark_summary.md` record a **PASS** (`12/12` checks) against the `v0.5.0` (Phase 3) PQC baseline.

### CLI Usage (`src/eval_benchmark.py`)

```bash
# 1. Offline baseline threshold check (zero API calls, exits 0 on PASS / 1 on FAIL)
python src/eval_benchmark.py \
  --report data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json \
  --baseline data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json \
  --output data/eval_results/Partially_Hybrid_PQC_Auth_benchmark_report.json

# 2. Filter retrieval modes and supply custom JSON threshold overrides
python src/eval_benchmark.py \
  --report data/eval_results/Partially_Hybrid_PQC_Auth_eval_report.json \
  --modes hybrid_rrf,hybrid_reranked \
  --thresholds path/to/thresholds.json \
  --output data/eval_results/custom_benchmark_report.json

# 3. Live Gemini RAGAS re-scoring + benchmark gate (requires GEMINI_API_KEY)
python src/eval_benchmark.py --live --max-samples 12 --output data/eval_results/live_benchmark_report.json
```

### GitHub Actions CI/CD (`.github/workflows/eval_ci.yml`)
- **`offline-validation` (automatic on `push` to `main` and `pull_request`):** Runs with `permissions: contents: read`, `pip` caching, and zero secret access. Executes all 9 offline test suites (`test_sanity.py`, `test_eval_dataset.py`, `test_eval_scoring.py`, `test_eval_benchmark.py`, `test_auth_storage.py`, `test_qdrant_multichat.py`, `test_pgvector_multichat.py`, `test_ui_app.py`, `test_deploy_infra.py`), runs `src/eval_benchmark.py` against the tracked PQC baseline, and uploads the benchmark JSON/Markdown artifacts.
- **`live-ragas-benchmark` (manual `workflow_dispatch` with `run_live_eval: true`):** Preserves Free Tier Gemini quota by running live RAGAS scoring only on manual dispatch. Verifies `secrets.GEMINI_API_KEY` presence without echoing it, validates PDF availability (or downloads via optional `pdf_url` input), and uploads live benchmark artifacts.

---

## Project Structure

```text
Vidya/
├── .env.example                    # Environment variables template
├── .gitignore                      # Security filters (blocks .env, .streamlit/secrets.toml, venv, *.pdf)
├── .dockerignore                   # Build-context exclusions preserving assets/ & data/eval_results/
├── Dockerfile                      # Hardened python:3.13-slim image (non-root vidya, :8501, FlashRank pre-cache)
├── docker-compose.yml              # Container deployment for vidya (.env) with healthcheck
├── packages.txt                    # Debian apt dependency (libgomp1) for Streamlit Community Cloud
├── .streamlit/
│   ├── config.toml                 # Light Mode Default [theme] & hardened [server] settings
│   └── secrets.toml.example        # Placeholder-only Streamlit Cloud secrets schema
├── .github/
│   └── workflows/
│       └── eval_ci.yml             # Offline CI (push/PR) + manual live workflow_dispatch
├── supabase/
│   └── schema.sql                  # Postgres DDL (5 tables, pgvector halfvec(3072) HNSW, match_document_chunks RPC, RLS)
├── dev/
│   ├── CHANGELOG.md                # Keep a Changelog per-phase & milestone history
│   ├── SRS.md                      # Software Requirements Specification & milestone roadmap
│   ├── UI_RULES.md                 # UI/UX design system & styling guidelines
│   ├── deployment.md               # Streamlit Community Cloud & Docker Compose deployment guide
│   └── mcp.md                      # FastMCP server usage & Cursor/Claude Desktop setup
├── README.md                       # Recruiter-first showcase, architecture & setup guide
├── app.py                          # NotebookLM 3-pane Streamlit UI with hybrid controls, toasts & chunk inspector
├── mcp_config.json.example         # Example MCP client configuration for Cursor / Claude Desktop
├── requirements.txt                # Pinned production dependencies
├── assets/                         # Demo GIF, logo SVG & sample PDFs for empirical verification
├── src/
│   ├── __init__.py
│   ├── config.py                   # Centralized settings, guarded os.getenv -> st.secrets bridge, gates & thresholds
│   ├── auth.py                     # Argon2id + HS256 JWT auth, HttpOnly cookies, and Guest Demo workflow
│   ├── storage.py                  # Supabase Postgres & private Storage repository + in-memory test backend
│   ├── ingestion.py                # PDF extraction, sanitization, chunking, pgvector/ChromaDB indexing & background uploads
│   ├── chain.py                    # Scoped pgvector/ChromaDB hybrid retriever (BM25 + RRF + FlashRank) & QA chain
│   ├── mcp_server.py               # FastMCP server exposing document tools to external agents
│   ├── eval_dataset.py             # Synthetic QA dataset generator & lineage-preserving CLI
│   ├── eval_scoring.py             # 3-mode RAGAS scoring suite & atomic report generator
│   └── eval_benchmark.py           # Regression benchmark harness & CI threshold gate CLI
├── tests/
│   ├── test_sanity.py              # Offline sanity & hybrid retrieval unit tests
│   ├── test_eval_dataset.py        # Offline synthetic QA dataset generator tests
│   ├── test_eval_scoring.py        # Offline RAGAS scoring suite tests
│   ├── test_eval_benchmark.py      # Offline regression benchmark & CI workflow YAML tests
│   ├── test_auth_storage.py        # Offline auth, JWT cookie, and storage quota tests
│   ├── test_qdrant_multichat.py     # Offline legacy Qdrant scoping & multi-chat isolation tests (retained in CI)
│   ├── test_pgvector_multichat.py    # Offline pgvector scoping, NUL-byte sanitization & background upload tests
│   ├── test_ui_app.py              # Offline AppTest UI, toast notifications & config theme tests
│   └── test_deploy_infra.py        # Offline Dockerfile, Compose, st.secrets & hygiene tests
└── data/
    ├── chroma_db/                  # Persistent local vector database storage (git-ignored)
    ├── eval_chroma_db/             # Isolated evaluation vector store (git-ignored)
    ├── eval_datasets/              # Tracked synthetic QA datasets (JSONL + .meta.json)
    ├── eval_results/               # Tracked RAGAS eval & benchmark baseline reports
    ├── summaries/                  # Auto-generated broad summary markdown caches (git-ignored)
    └── uploads/                    # Local scratch space for uploaded files
```
