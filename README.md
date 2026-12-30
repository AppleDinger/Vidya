# 📖 Vidya (विद्या) — Document Intelligence & Grounded Hybrid RAG

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.35%2B-FF4B4B.svg)](https://streamlit.io/)
[![LangChain](https://img.shields.io/badge/LangChain-1.x-green.svg)](https://www.langchain.com/)
[![Supabase pgvector](https://img.shields.io/badge/Supabase-Postgres%20%2B%20pgvector-3ECF8E.svg)](https://supabase.com/)
[![Google Gemini](https://img.shields.io/badge/Google%20Gemini-2.5%20Flash%20%7C%20Embedding--001-4285F4.svg)](https://aistudio.google.com/)
[![MCP](https://img.shields.io/badge/MCP-FastMCP%20Server-8A2BE2.svg)](https://modelcontextprotocol.io/)

**Vidya** (Sanskrit for *Knowledge* or *Learning*) is an enterprise-grade Retrieval-Augmented Generation (RAG) and Model Context Protocol (MCP) platform engineered for high-precision document intelligence. It transforms dense, unstructured PDFs (research papers, financial filings, technical documentation) into an interactive, multi-chat conversational knowledge base with **multi-tenant Supabase Storage + `pgvector` (or optional Qdrant) isolation, hybrid lexical + semantic retrieval, resilient cross-encoder reranking, background PDF indexing, verifiable `[Page X]` citations, and strict anti-hallucination guardrails**.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    subgraph Ingestion["1. Async Document Ingestion & Multi-Tenant Storage"]
        PDF["Uploaded PDF(s) (<= 20 MB user / <= 5 MB guest)"] --> Loader["PyPDFLoader (1-Indexed Page Extraction)"]
        Loader --> Splitter["RecursiveCharacterTextSplitter\n(chunk_size=1000, overlap=200)"]
        Splitter --> Summary["Broad Summary File Generator\n(doc_type=broad_summary)"]
        PDF --> Bucket[("Supabase Private Storage\n({user_id}/{file_hash}.pdf)")]
        Summary --> Embedder["Google models/gemini-embedding-001\n(3072-dim + 429 backoff)"]
        Splitter --> Embedder
        Embedder --> VectorDB[("Supabase pgvector (halfvec(3072) HNSW)\nor Optional Scoped Qdrant / Local ChromaDB")]
    end

    subgraph Retrieval["2. Scoped Hybrid Retrieval & Resilient Reranking"]
        UserQuery["User / Agent Query"] --> History["Per-Chat Postgres History"]
        History --> Reformulator["History-Aware Query Reformulator\n(Gemini 2.5 Flash)"]
        Reformulator --> Standalone["Standalone Search Query"]
        Standalone --> Dense["Scoped Dense Search\n(match_document_chunks RPC / Qdrant must-filter)"]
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
        Output --> UI["Editorial Precision 3-Pane UI + Background Upload Manager"]
        Reranker --> UI
        Reranker --> MCP["FastMCP Server (src/mcp_server.py)\nsearch_documents | list_indexed_documents"]
    end
```

---

## 💡 Key AI Engineering Decisions

| Dimension | Implementation | Technical Justification |
| :--- | :--- | :--- |
| **Chunking Strategy** | `RecursiveCharacterTextSplitter` (`size=1000`, `overlap=200`) | Splits along `\n\n`, `\n`, spaces, and characters to preserve paragraph semantics while preventing context loss across chunk seams. |
| **Embeddings** | Google `models/gemini-embedding-001` (`normalize_embedding_model`) | 3072-dim semantic representations with automatic legacy alias upgrade (`text-embedding-004`, `gemini-embedding-004`) and Free Tier `429` backoff. |
| **Multi-Tenant Vector Store** | **Supabase `pgvector` (`halfvec(3072)` HNSW)** default; optional **Qdrant** / local **ChromaDB** | Zero-extra-vendor cloud persistence in Postgres with `halfvec(3072)` HNSW indexing, RLS + `service_role` grants, and mandatory `(user_id, document_id)` scoping across all chats. |
| **Hybrid Search (RRF)** | Scoped Dense (`match_document_chunks` RPC / Qdrant) + `BM25Retriever` via `EnsembleRetriever` | Combines semantic similarity with exact lexical/acronym matching (critical for technical terms, RFCs, and equations) using Reciprocal Rank Fusion. |
| **Second-Stage Reranker** | `_ResilientRerankRetriever` (`FlashRank` `ms-marco-MiniLM-L-12-v2`) | Cross-encoder reranks fused candidates down to Top-N=4 and degrades cleanly to Hybrid RRF order if FlashRank ONNX/tokenizer fails in serverless PaaS environments. |
| **Background Ingestion** | `BackgroundUploadManager` + `@st.fragment(run_every=2)` | Daemon worker threads continue PDF parsing, summarization, and batched embedding across chat switches, cancelling only manually or on sign-out with partial-write rollback. |
| **Inference Model** | `gemini-2.5-flash` (`temperature=0.0`, automatic 429/503 fallback) | Zero temperature enforces deterministic, non-creative synthesis tethered strictly to retrieved chunks. |
| **Hallucination Safeguards** | Negative constraint prompting + strict fallback | Explicit system mandate: If context is insufficient, respond with *"I cannot find this information in the uploaded document(s)."* |
| **MCP Interoperability** | `FastMCP` / `MCPServer` (`src/mcp_server.py`) | Exposes `search_documents` and `list_indexed_documents` over stdio so Cursor, Claude Desktop, and coding agents can query Vidya's local ChromaDB store directly. |
| **Inspectability** | Collapsible UI Chunk Inspector | Displays raw text snippets, 1-indexed page numbers, chunk indices, and FlashRank relevance scores for instant auditing. |

---

## 🚀 Quickstart & Local Setup

### 1. Prerequisites
- Python 3.10, 3.11, 3.12, or 3.13
- Google Gemini API Key ([Get an API key at Google AI Studio](https://aistudio.google.com/))

### 2. Clone Repository & Setup Virtual Environment

```bash
# Clone the repository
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

Edit `.env` and add your Gemini API key:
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

---

## 🔌 Model Context Protocol (MCP) Integration

Vidya includes a built-in MCP server ([`src/mcp_server.py`](file:///c:/Users/ramhm/Desktop/Ram_imp/Vidya/src/mcp_server.py)) exposing two tools to external AI agents:
- **`search_documents(query: str, k: int = 4, use_hybrid: bool = True)`**: Performs hybrid semantic + BM25 search with FlashRank reranking over Vidya's persistent ChromaDB store, returning chunks with source filename, page number, and relevance score.
- **`list_indexed_documents()`**: Lists all indexed PDFs, page counts, total chunks, and storage path.

### Inspect with FastMCP CLI
```bash
mcp dev src/mcp_server.py
```

### Connect from Claude Desktop / Cursor
Use [`mcp_config.json.example`](file:///c:/Users/ramhm/Desktop/Ram_imp/Vidya/mcp_config.json.example) as a template:
```json
{
  "mcpServers": {
    "vidya-docs": {
      "command": "python",
      "args": ["src/mcp_server.py"],
      "env": {
        "GEMINI_API_KEY": "your_api_key_here"
      }
    }
  }
}
```

---

## 📂 Project Structure

```text
Vidya/
├── .env.example                    # Environment variables template
├── .gitignore                      # Security filters (blocks .env, .streamlit/secrets.toml, venv, *.pdf)
├── .dockerignore                   # Build-context exclusions preserving assets/ & data/eval_results/
├── Dockerfile                      # Hardened python:3.13-slim image (non-root vidya, :8501, FlashRank pre-cache)
├── docker-compose.yml              # vidya service (.env) + optional --profile local-qdrant service
├── packages.txt                    # Debian apt dependency (libgomp1) for Streamlit Community Cloud
├── .streamlit/
│   ├── config.toml                 # Light Mode Default [theme] & hardened [server] settings
│   └── secrets.toml.example        # Placeholder-only Streamlit Cloud secrets schema
├── .github/
│   └── workflows/
│       └── eval_ci.yml             # Offline CI (push/PR) + manual live workflow_dispatch
├── supabase/
│   └── schema.sql                  # Postgres DDL (5 tables, pgvector halfvec(3072) HNSW, match_document_chunks RPC, RLS)
├── GEMINI.md                       # Project instructions, engineering constraints & GSD documentation rules
├── dev/
│   ├── CHANGELOG.md                # Keep a Changelog per-phase & milestone history
│   ├── SRS.md                      # Software Requirements Specification & milestone roadmap
│   └── UI_RULES.md                 # UI/UX design system & styling guidelines
├── README.md                       # System documentation & architectural spec
├── app.py                          # NotebookLM 3-pane Streamlit UI with hybrid controls & chunk inspector
├── mcp_config.json.example         # Example MCP client configuration for Cursor / Claude Desktop
├── requirements.txt                # Pinned production dependencies
├── assets/                         # Logo SVG & sample PDFs for empirical verification
├── src/
│   ├── __init__.py
│   ├── config.py                   # Centralized settings, guarded os.getenv -> st.secrets bridge, gates & thresholds
│   ├── auth.py                     # Argon2id + HS256 JWT auth, HttpOnly cookies, and Guest Demo workflow
│   ├── storage.py                  # Supabase Postgres & private Storage repository + in-memory test backend
│   ├── ingestion.py                # PDF extraction, chunking, Qdrant scoped upserts & ChromaDB persistence
│   ├── chain.py                    # Scoped Qdrant/ChromaDB hybrid retriever (BM25 + RRF + FlashRank) & QA chain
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
│   ├── test_qdrant_multichat.py     # Offline Qdrant scoping & multi-chat isolation tests
│   ├── test_ui_app.py              # Offline AppTest UI & config theme verification tests
│   └── test_deploy_infra.py        # Offline Dockerfile, Compose, st.secrets & hygiene tests
└── data/
    ├── chroma_db/                  # Persistent local vector database storage (git-ignored)
    ├── eval_chroma_db/             # Isolated evaluation vector store (git-ignored)
    ├── eval_datasets/              # Tracked synthetic QA datasets (JSONL + .meta.json)
    ├── eval_results/               # Tracked RAGAS eval & benchmark baseline reports
    └── uploads/                    # Local scratch space for uploaded files
```

---

## 📊 Evaluation & Regression Benchmarking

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

## ☁️ Deployment Guide (`v0.7.0`)

Vidya supports two production-ready deployment targets using a centralized `os.getenv` -> `st.secrets` configuration bridge (`src/config.py`) while keeping CLI and MCP workflows completely isolated from Streamlit.

### Option A: Streamlit Community Cloud (`share.streamlit.io`)

1. **Provision Supabase (Postgres + Private Storage + `pgvector`):**
   - Run [`supabase/schema.sql`](file:///c:/Users/ramhm/Desktop/Ram_imp/Vidya/supabase/schema.sql) in your Supabase **SQL Editor** (provisions the 5 relational tables, `document_chunks` `halfvec(3072)` HNSW table, `match_document_chunks` RPC, RLS locks, and `service_role` grants) and create a private Storage bucket named `vidya-pdfs`.
   - Vidya automatically routes to **Supabase `pgvector`** whenever `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` are configured and `QDRANT_URL` is unset (no external vector DB account required).
2. **Push `main` to GitHub:**
   Ensure `.env`, `.streamlit/secrets.toml`, `*.pdf`, and local vector directories remain excluded by `.gitignore`.
3. **Create App on Streamlit Community Cloud:**
   - Open [share.streamlit.io](https://share.streamlit.io/) -> **Create app**, select `AppleDinger/Vidya` and branch `main`, and set **Main file path** to `app.py`.
   - Open **Advanced settings** and set **Python version** to **`3.13`**.
   - Streamlit Cloud automatically installs `packages.txt` (`libgomp1` for `onnxruntime`) and `requirements.txt`, and applies `.streamlit/config.toml` (`headless = true`, `enableXsrfProtection = true`, `maxUploadSize = 20`).
4. **Configure Encrypted Secrets:**
   - Open **App Settings -> Secrets** and paste the schema from [`.streamlit/secrets.toml.example`](file:///c:/Users/ramhm/Desktop/Ram_imp/Vidya/.streamlit/secrets.toml.example), replacing all `your_*` placeholders with live values:
     - `GEMINI_API_KEY` (`GEMINI_MODEL_NAME = "gemini-2.5-flash"`, `GEMINI_EMBEDDING_MODEL = "models/gemini-embedding-001"`)
     - `SUPABASE_URL` (`https://<project-ref>.supabase.co`), `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET = "vidya-pdfs"`
     - Optional legacy override: `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION_NAME` (leave commented/placeholder to use Supabase `pgvector`)
     - `JWT_SECRET_KEY`, `JWT_TTL_HOURS = 24`, `AUTH_COOKIE_SECURE = "true"` (required for HTTPS `HttpOnly; Secure` cookies), `DEMO_GUEST_EMAIL = "guest@vidya.demo"`
5. **Pre-seed Guest Demo Document (Recommended):**
   - Because `*.pdf` is gitignored, `assets/Partially_Hybrid_PQC_Auth.pdf` is absent from the cloned PaaS repo. Seed `guest@vidya.demo` once locally against `.env` (uploading to `vidya-pdfs` and indexing `document_chunks` in Supabase `pgvector`) so Guest Demo Q&A works immediately for visitors.

### Option B: Docker & Docker Compose

1. **Prepare `.env`:**
   ```bash
   cp .env.example .env     # Linux/macOS
   copy .env.example .env   # Windows
   ```
   Populate `GEMINI_API_KEY`, `SUPABASE_*`, and `JWT_SECRET_KEY` (keep `AUTH_COOKIE_SECURE=false` for local `http://localhost:8501`). Leave `QDRANT_*` commented to use Supabase `pgvector`.
2. **Cloud Backend Mode (Supabase `pgvector` or Qdrant Cloud):**
   ```bash
   docker compose up --build -d
   curl --fail http://localhost:8501/_stcore/health
   ```
   Runs the hardened non-root `vidya` container (`python:3.13-slim`, pre-cached FlashRank `ms-marco-MiniLM-L-12-v2`, exposed on port `8501`).
3. **Isolated Local Qdrant Mode (`--profile local-qdrant`):**
   ```bash
   VECTOR_BACKEND=qdrant QDRANT_URL=http://qdrant:6333 QDRANT_API_KEY=local-dev-qdrant-key \
     docker compose --profile local-qdrant up --build -d
   ```
   Starts `qdrant/qdrant:v1.15.1` (`6333`/`6334`, named volume `qdrant_storage`, `/readyz` healthcheck) alongside `vidya` for isolated local testing.

---

## 💼 Resume & Interview Bullet Points

- **Architected "Vidya"**, an enterprise conversational RAG & MCP platform integrating **LangChain**, **Google Gemini 2.5**, and **ChromaDB** for verifiable PDF document intelligence.
- **Engineered a two-stage hybrid retrieval pipeline** combining dense `gemini-embedding-001` vectors with sparse `BM25` lexical search via **Reciprocal Rank Fusion (RRF)** and **FlashRank** cross-encoder reranking.
- **Eliminated hallucinations** by deploying a deterministic multi-stage conversational chain with history-aware query reformulation, zero-temperature inference, and strict fallback constraints.
- **Exposed a standardized Model Context Protocol (MCP) server** (`FastMCP`) enabling external AI coding agents (Cursor, Claude Desktop) to search and audit indexed PDFs with page-level lineage.
