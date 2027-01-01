# ☁️ Deployment Guide (`v1.0.0`)

Vidya uses a centralized `os.getenv` -> `st.secrets` configuration bridge ([`src/config.py`](../src/config.py)) across both **Streamlit Community Cloud** and **Docker / Docker Compose**, while keeping CLI and MCP workflows completely isolated from Streamlit.

---

## Option A: Streamlit Community Cloud (`share.streamlit.io`)

1. **Provision Supabase (Postgres + Private Storage + `pgvector`):**
   - Run [`supabase/schema.sql`](../supabase/schema.sql) in your Supabase **SQL Editor** (provisions the 5 relational tables, `document_chunks` `halfvec(3072)` HNSW table, `match_document_chunks` RPC, RLS locks, and `service_role` grants) and create a private Storage bucket named `vidya-pdfs`.
   - Vidya routes all multi-tenant cloud vector indexing and retrieval to **Supabase `pgvector`** whenever `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` are configured.

2. **Push `main` to GitHub:**
   Ensure `.env`, `.streamlit/secrets.toml`, `*.pdf`, and local vector directories remain excluded by [`.gitignore`](../.gitignore).

3. **Create App on Streamlit Community Cloud:**
   - Open [share.streamlit.io](https://share.streamlit.io/) -> **Create app**, select your fork/repo and branch `main`, and set **Main file path** to `app.py`.
   - Open **Advanced settings** and set **Python version** to **`3.13`**.
   - Streamlit Cloud automatically installs [`packages.txt`](../packages.txt) (`libgomp1` for `onnxruntime`) and [`requirements.txt`](../requirements.txt), and applies [`.streamlit/config.toml`](../.streamlit/config.toml) (`headless = true`, `enableXsrfProtection = true`, `maxUploadSize = 20`).

4. **Configure Encrypted Secrets:**
   - Open **App Settings -> Secrets** and paste the schema from [`.streamlit/secrets.toml.example`](../.streamlit/secrets.toml.example), replacing all `your_*` placeholders with live values:
     - `GEMINI_API_KEY` (`GEMINI_MODEL_NAME = "gemini-2.5-flash"`, `GEMINI_EMBEDDING_MODEL = "models/gemini-embedding-001"`)
     - `SUPABASE_URL` (`https://<project-ref>.supabase.co`), `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET = "vidya-pdfs"`
     - `JWT_SECRET_KEY`, `JWT_TTL_HOURS = 24`, `AUTH_COOKIE_SECURE = "true"` (required for HTTPS `HttpOnly; Secure` cookies), `DEMO_GUEST_EMAIL = "guest@vidya.demo"`

5. **Pre-seed Guest Demo Document (Recommended):**
   - Because `*.pdf` is gitignored, `assets/Partially_Hybrid_PQC_Auth.pdf` is absent from the cloned PaaS repo. Seed `guest@vidya.demo` once locally against `.env` (uploading to `vidya-pdfs` and indexing `document_chunks` in Supabase `pgvector`) so Guest Demo Q&A works immediately for visitors.

---

## Option B: Docker & Docker Compose

1. **Prepare `.env`:**
   ```bash
   cp .env.example .env     # Linux/macOS
   copy .env.example .env   # Windows
   ```
   Populate `GEMINI_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`, and `JWT_SECRET_KEY` (keep `AUTH_COOKIE_SECURE=false` for local `http://localhost:8501`).

2. **Build & Run Container (`vidya`):**
   ```bash
   docker compose up --build -d
   curl --fail http://localhost:8501/_stcore/health
   ```
   Runs the hardened non-root `vidya` container ([`Dockerfile`](../Dockerfile): `python:3.13-slim`, pre-cached FlashRank `ms-marco-MiniLM-L-12-v2`, exposed on port `8501`) backed by Supabase Postgres, Storage, and `pgvector`.
