# Vidya

## What This Is

**Vidya** (विद्या, Sanskrit for *Knowledge* or *Learning*) is an enterprise-grade Document Intelligence & Conversational RAG platform built with Streamlit, LangChain, ChromaDB, Google Gemini, and FastMCP. It transforms dense, multi-page PDFs into an interactive, multi-turn knowledge base with hybrid lexical + semantic retrieval, cross-encoder reranking, verifiable `[Page X]` citations, and Model Context Protocol (MCP) interoperability for external AI agents.

## Core Value

Verifiable, citation-backed document intelligence with strict anti-hallucination guardrails — every claim is grounded in retrieved chunks with auditable page lineage, or explicitly declined when context is insufficient.

## Current Milestone: v0.5 RAGAS Automated Evaluation Pipeline

**Goal:** Build an automated RAGAS evaluation, scoring, and CI regression benchmarking pipeline to empirically measure and safeguard Vidya's retrieval and zero-hallucination grounding quality.

**Target features:**
- Synthetic QA dataset generation from representative technical PDFs
- Automated RAGAS scoring suite (Faithfulness, Answer Relevance, Context Recall, Context Precision)
- CI-integrated regression benchmarking harness to prevent retrieval or grounding degradation

## Requirements

### Validated

- ✓ **Project Scaffolding & Environment (`v0.1.0`)**: Modular Python package layout (`src/`, `tests/`, `data/`), `requirements.txt`, `.gitignore`, and `.env.example`.
- ✓ **Centralized Config & Secret Safeguards (`v0.1.0` → `v0.4.0`)**: Single-source configuration (`src/config.py`) with `.env` loading, `GEMINI_API_KEY` / `GOOGLE_API_KEY` fallback validation, and legacy model alias upgrades.
- ✓ **PDF Ingestion & Semantic Chunking (`v0.1.0`)**: `PyPDFLoader` with normalized 1-indexed page numbers, file lineage metadata (`source`, `file_name`, `page`, `chunk_index`), and `RecursiveCharacterTextSplitter` (`chunk_size=1000`, `chunk_overlap=200`).
- ✓ **Persistent ChromaDB & Resilient Embeddings (`v0.1.0` → `v0.4.0`)**: Disk-backed ChromaDB vector store (`data/chroma_db/`) using Google `models/gemini-embedding-001`, batched ingestion (`batch_size=80`) with `429` backoff, and `_ResilientGoogleEmbeddings` retry handling (`src/ingestion.py`).
- ✓ **Grounded Conversational Retrieval (`v0.1.0` → `v0.3.0`)**: History-aware query reformulation (`create_history_aware_retriever`), deterministic prompting (`temperature=0.0`), inline `[Page X]` citations, and strict anti-hallucination fallback (`src/chain.py`).
- ✓ **Streamlit UI & Source Inspectability (`v0.1.0` → `v0.4.0`)**: Chat interface (`app.py`) with model selector, collapsible chunk & `Rerank Score` inspector (`render_source_chunks`), hybrid search & reranker toggles, and RRF weight slider.
- ✓ **Model Context Protocol Server (`v0.2.0` → `v0.4.0`)**: Stdio MCP server (`src/mcp_server.py`) supporting `mcp` 1.x (`FastMCP`) and 2.x (`MCPServer`), exposing `search_documents` (with `use_hybrid`, `use_reranker`, `Rerank Score`) and `list_indexed_documents`, plus `mcp_config.json.example`.
- ✓ **Hybrid Search & Cross-Encoder Reranking (`v0.4.0`, Phase 1)**: Persistent `BM25Retriever` reconstruction (`get_all_documents_from_vectorstore`), Reciprocal Rank Fusion via `EnsembleRetriever` (`build_hybrid_retriever`), and second-stage `FlashrankRerank` (`ms-marco-MiniLM-L-12-v2`).
- ✓ **Verification & Empirical Q&A (`v0.1.0` → `v0.4.0`, Phase 1)**: Offline sanity suite (`tests/test_sanity.py`) and live empirical verification of 20-page `assets/Partially_Hybrid_PQC_Auth.pdf` (165 chunks) via both Streamlit RAG chain and MCP tools.
- ✓ **Synthetic QA Dataset Generation (`v0.5.0`, Phase 2)**: Deterministic, strictly grounded QA synthesis (`src/eval_dataset.py`), centralized `EVAL_DATASETS_DIR`/`DEFAULT_EVAL_*` config (`src/config.py`), offline test suite (`tests/test_eval_dataset.py`), and validated 12-sample PQC dataset (`data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl`) — Phase 2.
- ✓ **Automated RAGAS Scoring Suite (`v0.5.0`, Phase 3)**: Empirically evaluated `dense_only`, `hybrid_rrf`, and `hybrid_reranked` across *Faithfulness*, *Answer Relevance*, *Context Recall*, and *Context Precision* (`src/eval_scoring.py`, `ragas==0.4.4`, `tests/test_eval_scoring.py`, and tracked baseline reports in `data/eval_results/`) — Phase 3.

### Active

- [ ] **CI Regression Benchmarking (`v0.5.0`, Phase 4)**: Automated threshold-enforcing benchmark harness integrated into testing/CI to prevent retrieval or grounding regressions.

### Out of Scope

- **Cloud Deployment & Containerization (`v0.6.0`)**: Streamlit Community Cloud deployment, `Dockerfile`, and `docker-compose.yml` — deferred to the v0.6 milestone.
- **Portfolio Demonstration Asset (`v0.7.0`)**: Recorded video walkthrough and recruiter showcase — deferred to the v0.7 milestone.
- **Non-grounded generation (`temperature > 0`)**: Excluded by the core zero-hallucination mandate.

## Context

- **Codebase state (`v0.4.0`):** `app.py`, `src/config.py`, `src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`, `tests/test_sanity.py`, `tests/check_gemini_quota.py`.
- **Default stack:** Python 3.10+, Streamlit, LangChain (`1.x` / `langchain_classic` compat), ChromaDB, `gemini-2.5-flash`, `models/gemini-embedding-001`, `rank_bm25`, `flashrank` (`ms-marco-MiniLM-L-12-v2`), `mcp[cli]`.
- **Architectural rules:** Governed by `AGENTS.md` (strict layer separation, centralized paths/settings in `src/config.py`, `temperature=0.0`, inspectable chunks always preserved, no committed secrets).

## Constraints

- **Zero Hallucination**: `temperature` must remain `0.0` and answers must cite `[Page X]` or emit the explicit insufficient-context fallback.
- **Module Boundaries**: Keep UI logic in `app.py`, ingestion in `src/ingestion.py`, retrieval/chain in `src/chain.py`, MCP tools in `src/mcp_server.py`, and configuration in `src/config.py`.
- **Secrets & Data Hygiene**: Never commit `.env`, API keys, or `data/chroma_db/`. Always gate GenAI calls with `is_api_key_configured()`.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Recursive chunking (`1000` chars / `200` overlap) | Preserves paragraph semantics without losing context across seams | ✓ Good |
| Deterministic `temperature=0.0` + negative-constraint prompt | Enforces grounded `[Page X]` citations and prevents fabrication | ✓ Good |
| Google Gemini 2.5 (`gemini-2.5-flash` + `models/gemini-embedding-001`) | Low-latency reasoning and high-precision embeddings with legacy `.env` alias support | ✓ Good |
| ChromaDB + `BM25Retriever` RRF (`EnsembleRetriever`) | Combines semantic recall with exact lexical/acronym matching for technical PDFs | ✓ Good |
| Local `FlashrankRerank` (`ms-marco-MiniLM-L-12-v2`) | Fast cross-encoder precision refinement without extra LLM API calls | ✓ Good |
| Batched ingestion (`batch_size=80`) + exponential backoff | Prevents Gemini Free Tier `429` / transient `500` failures on large PDFs | ✓ Good |
| Dual `mcp` 1.x (`FastMCP`) / 2.x (`MCPServer`) support | Maintains compatibility across MCP SDK versions for Cursor & Claude Desktop | ✓ Good |
| Direct structured Gemini synthesis (`temperature=0.0`) over `src/ingestion.py` chunks (`src/eval_dataset.py`) | Preserves 1-indexed page/chunk lineage, survives Gemini Free Tier quotas, and keeps Phase 2 dependency-free | ✓ Good |
| Auditable Vidya JSONL lineage + `to_ragas_records()` projection | Retains full page/chunk provenance on disk while exposing strict RAGAS `SingleTurnSample` fields for Phase 3 | ✓ Good |
| `chunk_index` proximity guard (`max_chunk_gap <= 2`) in `sample_chunk_groups` | Prevents multi-context questions from bridging across filtered bibliography blocks | ✓ Good |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition` or phase completion):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted
6. Sync `CHANGELOG.md` (dated phase entry under `[Unreleased]`) and `SRS.md` (requirement statuses & milestone table) per `GEMINI.md`

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state
5. Promote `[Unreleased]` in `CHANGELOG.md` to a versioned release heading and update `SRS.md` baseline version

---
*Last updated: 2026-12-08 after Phase 3*
