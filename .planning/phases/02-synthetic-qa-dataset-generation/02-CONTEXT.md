# Phase 2: Synthetic QA Dataset Generation - Context

**Gathered:** 2026-12-06
**Status:** Ready for planning
**Source:** Migrated from root `AGENTS.md` (operational standards, architectural boundaries, security safeguards, and coding conventions) + `ROADMAP.md` / `REQUIREMENTS.md`

<domain>
## Phase Boundary

Automatically generate reproducible synthetic question-answer evaluation datasets with page lineage from representative technical PDFs (e.g., `assets/Partially_Hybrid_PQC_Auth.pdf`), persisted to JSON/JSONL with source file, 1-indexed page lineage, and question-type metadata, while handling Gemini rate limits gracefully via clear CLI/module entry points (`EVAL-01`, `EVAL-02`).

Automated RAGAS scoring (Phase 3) and CI regression benchmarking (Phase 4) are separate downstream phases.

</domain>

<decisions>
## Implementation Decisions

### Core Philosophy & Anti-Hallucination
- **D-01:** Enforce Vidya's zero-hallucination mandate: all generated reference answers and evaluation claims must be strictly grounded in source PDF chunks, with `temperature=0.0` for deterministic generation.
- **D-02:** Preserve auditable lineage on every generated dataset sample: retain `source` / `file_name`, 1-indexed `page` numbers, chunk indices, and question-type metadata.

### Architectural Boundaries & Configuration
- **D-03:** Keep `src/config.py` as the single source of truth for paths (`DATA_DIR`, `CHROMA_DIR`, dataset output directories), default models (`gemini-2.5-flash`, `models/gemini-embedding-001`), and generation/rate-limit hyperparameters — never hardcode file paths or API keys in other modules.
- **D-04:** Maintain strict separation of concerns across `src/`: keep PDF loading/1-indexed page normalization/chunking in `src/ingestion.py`, RAG chain logic in `src/chain.py`, MCP tools in `src/mcp_server.py`, UI presentation in `app.py`, and place new evaluation dataset generation logic in a dedicated module under `src/` (with CLI/module entry points).

### Security & Secret Safeguards
- **D-05:** Gate all Google GenAI / Gemini endpoints with `src.config.is_api_key_configured()` before making API calls, failing gracefully with a clear error/CLI message when `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) is missing.
- **D-06:** Enforce strict `.gitignore` hygiene: never commit `.env`, `.env.local`, API keys, or local `data/chroma_db/` artifacts.

### Coding & Style Conventions (Future Reference)
- **D-07:** Adhere to PEP 8 formatting (4-space indentation, double quotes, `snake_case` modules/functions/variables, `UPPER_SNAKE_CASE` constants, `PascalCase` classes), explicit Python type annotations (`List[Document]`, `Optional[str]`, `str | Path`), and Google/Sphinx-style docstrings on every public function documenting parameters, returns, and rationale.
- **D-08:** Use conventional atomic commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`) and preserve existing comments/docstrings unrelated to active changes.

### the agent's Discretion
- Exact dataset file naming convention under `data/`, internal JSON/JSONL schema field names beyond required lineage (`source`, `file_name`, 1-indexed `page`, `chunk_index`, question type), and synthetic QA generation prompt/library choice (e.g., RAGAS `TestsetGenerator` vs. structured Gemini generation over `src/ingestion.py` chunks, subject to research findings and `requirements.txt` compatibility).

</decisions>

<specifics>
## Specific Ideas

- Primary validation target PDF: `assets/Partially_Hybrid_PQC_Auth.pdf` (20-page technical document already verified in Phase 1).
- Reuse Vidya's existing Gemini Free Tier rate-limit resilience patterns (batched calls, exponential backoff on `429`/`500`/`503`/`RESOURCE_EXHAUSTED`) and Windows-safe file/path handling (`pathlib.Path`).
- Support offline structural/unit tests (e.g., under `tests/`) alongside reproducible live generation via CLI/module entry points.

</specifics>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project & Codebase Standards
- `.planning/PROJECT.md` — Project mission, zero-hallucination constraints, and key architectural decisions
- `.planning/codebase/CONVENTIONS.md` — Detailed naming, formatting, import order, error handling, and logging conventions
- `.planning/codebase/ARCHITECTURE.md` — Layer separation and data flow across `app.py` and `src/`

### Requirements & Roadmap
- `.planning/REQUIREMENTS.md` — `EVAL-01` and `EVAL-02` acceptance criteria
- `.planning/ROADMAP.md` — Phase 2 goal, dependencies, and success criteria

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/config.py`: Centralized `BASE_DIR`, `DATA_DIR`, `CHROMA_DIR`, `DEFAULT_LLM_MODEL`, `DEFAULT_TEMPERATURE = 0.0`, `is_api_key_configured()`, `get_active_api_key()`.
- `src/ingestion.py`: `load_pdf()` (1-indexed page normalization), `chunk_documents()` (recursive chunking with `source`, `file_name`, `page`, `chunk_index`, `total_chunks`), and rate-limit retry patterns.

### Integration Points
- `src/config.py`: Add any Phase 2 dataset output path or synthetic QA default constants here rather than hardcoding paths.
- `tests/`: Existing `tests/test_sanity.py` pattern for offline unit/sanity verification.

</code_context>

<deferred>
## Deferred Ideas

- Automated RAGAS scoring across retrieval modes (`EVAL-03`, `EVAL-04`) — Phase 3
- CI regression benchmarking harness and thresholds (`EVAL-05`, `EVAL-06`) — Phase 4
- Cloud deployment / Docker (`v0.6`) and demo video (`v0.7`)

</deferred>

---

*Phase: 02-synthetic-qa-dataset-generation*
*Context gathered: 2026-12-06*
