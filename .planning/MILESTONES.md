# Project Milestones: Vidya

## v0.4 Hybrid RAG & MCP Foundation (Shipped: 2026-11-30)

**Delivered:** Enterprise-grade grounded PDF RAG platform powered by Google Gemini 2.5 Flash, `models/gemini-embedding-001`, persistent ChromaDB + BM25 Reciprocal Rank Fusion (RRF), FlashRank cross-encoder reranking, and FastMCP interoperability.

**Phases completed:** 1 (1 plan total — encompassing v0.1.0–v0.4.0 foundation & hybrid retrieval)

**Key accomplishments:**
- Built end-to-end PDF ingestion (`PyPDFLoader`, 1-indexed page lineage, `RecursiveCharacterTextSplitter` 1000/200) and persistent ChromaDB indexing with rate-limit batching (`batch_size=80`, `429` backoff) and `_ResilientGoogleEmbeddings`.
- Migrated stack to Google Gemini 2.5 (`gemini-2.5-flash` + `models/gemini-embedding-001`) with automatic legacy `.env` alias mapping (`src/config.py`) and zero-hallucination `temperature=0.0` `[Page X]` citation guardrails (`src/chain.py`).
- Implemented Hybrid Search (`BM25Retriever` + ChromaDB via `EnsembleRetriever` RRF) and local second-stage `FlashrankRerank` (`ms-marco-MiniLM-L-12-v2`) across both the Streamlit RAG chain (`app.py`) and MCP server (`src/mcp_server.py`).
- Exposed standardized `search_documents` and `list_indexed_documents` MCP tools compatible with `mcp` 1.x (`FastMCP`) and 2.x (`MCPServer`), verified live alongside multi-turn PDF Q&A on `assets/Partially_Hybrid_PQC_Auth.pdf` (20 pages, 165 chunks) and all 5 offline tests in `tests/test_sanity.py`.

**Git range:** `e23191d` → `dfe2565`

**What's next:** `v0.5` RAGAS Automated Evaluation Pipeline (Phases 2–4: Synthetic QA Dataset Generation, Automated Scoring Suite, and CI Regression Benchmarking).

---
