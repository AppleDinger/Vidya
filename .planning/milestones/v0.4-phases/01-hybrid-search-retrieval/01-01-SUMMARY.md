---
phase: 01-hybrid-search-retrieval
plan: 01
subsystem: retrieval
tags: [bm25, rrf, flashrank, gemini-2.5, mcp, chromadb]
one_liner: "Hybrid BM25 + RRF + FlashRank reranking, Gemini 2.5 migration, ingestion resilience, and empirical + MCP verification"
completed: 2026-11-30
---

# Phase 1 Plan 01 Summary: Hybrid Search & Retrieval Augmentation (`v0.4.0`)

All `v0.1.0`–`v0.4.0` foundational and Phase 1 deliverables shipped and verified on `2026-11-30`:

- **Models & Config (`src/config.py`, `.env.example`)**: Migrated defaults to `gemini-2.5-flash` and `models/gemini-embedding-001` with `_LEGACY_LLM_ALIASES` and `_LEGACY_EMBEDDING_ALIASES`.
- **Ingestion Resilience (`src/ingestion.py`)**: Added `get_all_documents_from_vectorstore()`, batched ChromaDB writes (`batch_size=80`) with `429` backoff, and `_ResilientGoogleEmbeddings`.
- **Hybrid Retrieval & Reranking (`src/chain.py`)**: Implemented `build_hybrid_retriever()` combining ChromaDB dense search + `BM25Retriever` via `EnsembleRetriever` (RRF) and `FlashrankRerank` (`ms-marco-MiniLM-L-12-v2`).
- **UI & MCP (`app.py`, `src/mcp_server.py`)**: Added Streamlit hybrid/reranker toggles, RRF weight slider, `render_source_chunks()` with `Rerank Score`, and updated MCP `search_documents(query, k=4, use_hybrid=True, use_reranker=True)`.
- **Verification**: Passed all 5 offline checks in `tests/test_sanity.py` and live empirical Q&A + MCP verification on `assets/Partially_Hybrid_PQC_Auth.pdf` (20 pages, 165 chunks).
