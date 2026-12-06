# Phase 2: Synthetic QA Dataset Generation - Research

**Researched:** 2026-12-06
**Domain:** Synthetic RAG Evaluation Dataset Generation (LangChain + Google Gemini + RAGAS Schema Compatibility)
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Core Philosophy & Anti-Hallucination
- **D-01:** Enforce Vidya's zero-hallucination mandate: all generated reference answers and evaluation claims must be strictly grounded in source PDF chunks, with `temperature=0.0` for deterministic generation.
- **D-02:** Preserve auditable lineage on every generated dataset sample: retain `source` / `file_name`, 1-indexed `page` numbers, chunk indices, and question-type metadata.

#### Architectural Boundaries & Configuration
- **D-03:** Keep `src/config.py` as the single source of truth for paths (`DATA_DIR`, `CHROMA_DIR`, dataset output directories), default models (`gemini-2.5-flash`, `models/gemini-embedding-001`), and generation/rate-limit hyperparameters — never hardcode file paths or API keys in other modules.
- **D-04:** Maintain strict separation of concerns across `src/`: keep PDF loading/1-indexed page normalization/chunking in `src/ingestion.py`, RAG chain logic in `src/chain.py`, MCP tools in `src/mcp_server.py`, UI presentation in `app.py`, and place new evaluation dataset generation logic in a dedicated module under `src/` (with CLI/module entry points).

#### Security & Secret Safeguards
- **D-05:** Gate all Google GenAI / Gemini endpoints with `src.config.is_api_key_configured()` before making API calls, failing gracefully with a clear error/CLI message when `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) is missing.
- **D-06:** Enforce strict `.gitignore` hygiene: never commit `.env`, `.env.local`, API keys, or local `data/chroma_db/` artifacts.

#### Coding & Style Conventions (Future Reference)
- **D-07:** Adhere to PEP 8 formatting (4-space indentation, double quotes, `snake_case` modules/functions/variables, `UPPER_SNAKE_CASE` constants, `PascalCase` classes), explicit Python type annotations (`List[Document]`, `Optional[str]`, `str | Path`), and Google/Sphinx-style docstrings on every public function documenting parameters, returns, and rationale.
- **D-08:** Use conventional atomic commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`) and preserve existing comments/docstrings unrelated to active changes.

### the agent's Discretion
- Exact dataset file naming convention under `data/`, internal JSON/JSONL schema field names beyond required lineage (`source`, `file_name`, 1-indexed `page`, `chunk_index`, question type), and synthetic QA generation prompt/library choice (e.g., RAGAS `TestsetGenerator` vs. structured Gemini generation over `src/ingestion.py` chunks, subject to research findings and `requirements.txt` compatibility).

### Deferred Ideas (OUT OF SCOPE)
- Automated RAGAS scoring across retrieval modes (`EVAL-03`, `EVAL-04`) — Phase 3
- CI regression benchmarking harness and thresholds (`EVAL-05`, `EVAL-06`) — Phase 4
- Cloud deployment / Docker (`v0.6`) and demo video (`v0.7`)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| EVAL-01 | System automatically generates synthetic question-answer-ground-truth evaluation pairs from representative technical PDFs (e.g., `assets/Partially_Hybrid_PQC_Auth.pdf`). | Direct structured Gemini generation via `ChatGoogleGenerativeAI.with_structured_output()` (`temperature=0.0`) over `src/ingestion.py`'s `load_pdf()` + `chunk_documents()` pipeline produces grounded single-hop and multi-context QA pairs within Gemini Free Tier quotas (`10–20` LLM calls vs. `50–150+` for `ragas.testset.TestsetGenerator`). |
| EVAL-02 | Generated synthetic QA datasets persist in a reproducible structured format (JSON/JSONL) retaining source document name, 1-indexed page lineage, and question-type metadata. | Persisting JSONL (and an optional JSON summary manifest) with RAGAS `SingleTurnSample`-compatible fields (`user_input`, `reference`, `reference_contexts`) alongside Vidya's auditable lineage fields (`sample_id`, `source`, `file_name`, `page`, `pages`, `chunk_index`, `chunk_indices`, `question_type`, `generation_model`, `seed`) satisfies Phase 2 lineage guarantees and feeds Phase 3 RAGAS scoring via explicit field mapping. |
</phase_requirements>

## Summary

Phase 2 requires generating reproducible, strictly grounded synthetic QA evaluation datasets with auditable 1-indexed page and chunk lineage from technical PDFs (specifically `assets/Partially_Hybrid_PQC_Auth.pdf`, verified at 20 pages and 165 chunks via `load_pdf()` + `chunk_documents()` `[VERIFIED: local execution of src/ingestion.py]`), while surviving Gemini Free Tier rate limits (`429 RESOURCE_EXHAUSTED` / `503 UNAVAILABLE`) and preserving strict module boundaries (`src/config.py`, `src/ingestion.py`, `src/chain.py`). Note that root `AGENTS.md` was migrated into `02-CONTEXT.md` and deleted per user request; no `GEMINI.md` file exists in the workspace `[VERIFIED: Test-Path GEMINI.md -> False]`.

The central architectural choice in Phase 2 is **direct structured Gemini generation over `src/ingestion.py` chunks** vs. **RAGAS `TestsetGenerator`**. Although `ragas==0.4.4` resolves cleanly in `./venv` (`Python 3.13.15`, `langchain==1.4.7`, `langchain-core==1.7.0`, `langchain-google-genai==4.4.2`) `[VERIFIED: pip install --dry-run ragas]`, using `TestsetGenerator` for Phase 2 introduces three severe drawbacks: (1) `TestsetGenerator` fires dozens to 100+ rapid-fire LLM calls for knowledge graph extraction, persona generation, and query evolution, which reliably triggers `429 RESOURCE_EXHAUSTED` on Gemini Free Tier (`5–10 RPM`, `20–500 RPD`) `[CITED: github.com/vibrantlabsai/ragas]` `[CITED: ai.google.dev]`; (2) `Testset.to_evaluation_dataset()` maps samples to `SingleTurnSample`, which omits custom `document_metadata` such as 1-indexed `page` and `chunk_index` `[CITED: docs.ragas.io]`; and (3) `ragas` is not yet in `requirements.txt` or `./venv`, and was flagged `[SUS]` by `package-legitimacy check` (`too-new`, `unknown-downloads`).

**Primary recommendation:** Build a dedicated `src/eval_dataset.py` module (with CLI `python -m src.eval_dataset`) that reuses `src.ingestion.load_pdf()` and `src.ingestion.chunk_documents()` directly, generates single-hop and multi-context QA pairs via `ChatGoogleGenerativeAI.with_structured_output()` at `temperature=0.0`, uses deterministic page-stratified sampling (`random.Random(seed)`), enforces sequential RPM pacing + exponential backoff + `AVAILABLE_LLM_MODELS` fallback, and persists JSONL records containing both RAGAS `SingleTurnSample` fields (`user_input`, `reference`, `reference_contexts`) and Vidya lineage fields (`source`, `file_name`, `page`, `pages`, `chunk_index`, `chunk_indices`, `question_type`).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Dataset paths, model defaults, rate-limit & seed defaults | Configuration (`src/config.py`) | — | Single source of truth for `DATA_DIR`, `DEFAULT_LLM_MODEL`, `DEFAULT_TEMPERATURE = 0.0`, and `is_api_key_configured()` (`D-03`, `D-05`). |
| PDF text extraction, 1-indexed page normalization, chunking | Ingestion (`src/ingestion.py`) | — | Preserves exact `source`, `file_name`, 1-indexed `page`, `chunk_index`, and `total_chunks` lineage without duplicating `PyPDFLoader` or splitter math (`D-04`). |
| Deterministic LLM instantiation | Reasoning (`src/chain.py`) | Dataset Generator (`src/eval_dataset.py`) | Reuses `get_llm()` (`temperature=0.0`) rather than constructing ad-hoc `ChatGoogleGenerativeAI` clients (`D-01`, `D-04`). |
| Chunk sampling, structured QA synthesis, rate-limit resilience, JSON/JSONL persistence | Dataset Generator (`src/eval_dataset.py`) | CLI entrypoint (`__main__`) | Keeps synthetic dataset logic decoupled from UI (`app.py`), MCP (`src/mcp_server.py`), and retrieval chains (`src/chain.py`) (`D-04`). |
| Offline structural/schema/lineage unit tests | Verification (`tests/`) | — | Validates deterministic sampling, JSONL round-trip, lineage integrity, and missing-key failures offline without consuming Gemini quota. |

## Standard Stack

### Core (Already Installed in `./venv` — Zero New Runtime Dependencies Required)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `langchain-google-genai` | `4.4.2` (`>=2.0.0` in `requirements.txt`) | `ChatGoogleGenerativeAI.with_structured_output()` at `temperature=0.0` | Already installed in `./venv` `[VERIFIED: pip list]`; `with_structured_output(schema, method='json_schema')` verified present `[VERIFIED: inspect.signature]`. |
| `pydantic` | `2.14.1` (transitive in `./venv`) | Strict schema validation for LLM structured output and serialized QA records | Already installed in `./venv` `[VERIFIED: pip list]`; native schema backend for `with_structured_output()`. |
| `langchain-core` | `1.7.0` (transitive in `./venv`) | `Document` abstraction carrying normalized PDF metadata | Already installed in `./venv` `[VERIFIED: pip list]`; native return type of `src/ingestion.py`. |
| `pypdf` | `6.21.2` (`>=4.2.0` in `requirements.txt`) | Underlying PDF text extractor behind `PyPDFLoader` | Already installed in `./venv` `[VERIFIED: pip list]`; powers `src.ingestion.load_pdf()`. |

### Supporting (Optional / Deferred to Phase 3 or Test Runner Choice)

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `ragas` [WARNING: flagged as suspicious — verify before using.] | `0.4.4` (PyPI latest) | `TestsetGenerator` / `SingleTurnSample` / `EvaluationDataset` | **Defer installation to Phase 3** (scoring suite), or install only after `checkpoint:human-verify` gate if `TestsetGenerator` is explicitly desired. |
| `pytest` [WARNING: flagged as suspicious — verify before using.] | `9.2.0` (PyPI latest) | Standard test runner (`pytest tests/`) | Only if upgrading from `tests/test_sanity.py`'s standalone `python tests/test_sanity.py` runner; requires `checkpoint:human-verify` gate before `pip install`. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Direct structured Gemini generation over `src/ingestion.py` chunks | `ragas.testset.TestsetGenerator` (`0.4.4`) | `TestsetGenerator` uses `KnowledgeGraph` + `default_transforms` (summary, keyphrase, NER, persona, evolution), firing ~50–150+ LLM calls per PDF (`429` risk on Gemini Free Tier), pulls 12 new transitive packages (`datasets`, `scikit-network`, `scipy`, `instructor`, etc.), and `to_evaluation_dataset()` drops custom `page`/`chunk_index` metadata unless sidecar-mapped `[CITED: docs.ragas.io]`. |
| Pure `json` / `jsonl` stdlib persistence | HuggingFace `datasets` (`Dataset.to_json`) | Stdlib `json` requires zero new dependencies, produces clean git-diffable UTF-8 JSONL/JSON on Windows, and avoids `pyarrow`/`multiprocess` overhead in Phase 2. |

**Installation:**
No new `pip install` commands are required for Phase 2 if using the recommended direct structured Gemini generator over existing `requirements.txt` packages.

**Version verification:**
- `ragas`: `pip index versions ragas` returned `0.4.4` (latest); `pip install --dry-run ragas` resolved `ragas-0.4.4` cleanly on Python `3.13.15` (`win_amd64`) alongside `langchain-1.4.7`, `langchain-core-1.7.0`, `pydantic-2.14.1` `[VERIFIED: pip index versions / pip install --dry-run]`.
- `pytest`: `pip index versions pytest` returned `9.2.0` (latest); `pip install --dry-run pytest` resolved cleanly (`pytest-9.2.0`, `iniconfig-2.3.1`, `pluggy-1.7.0`) `[VERIFIED: pip index versions / pip install --dry-run]`.

## Package Legitimacy Audit

> Audited per the Package Legitimacy Gate (`gsd-tools.cjs query package-legitimacy check --ecosystem pypi ragas pytest`).

| Package | Registry | Age / Published | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----------------|-----------|-------------|---------|-------------|
| `ragas` [WARNING: flagged as suspicious — verify before using.] | PyPI | `2026-11-14T03:08:42.979271Z` (`too-new`) | `unknown-downloads` | `https://github.com/vibrantlabsai/ragas` | `[SUS]` | Flagged — defer to Phase 3 or gate behind `checkpoint:human-verify` |
| `pytest` [WARNING: flagged as suspicious — verify before using.] | PyPI | `2026-10-27T21:30:19.131148Z` | `unknown-downloads` | `https://github.com/pytest-dev/pytest` | `[SUS]` | Flagged — optional (`tests/test_sanity.py` runs via `python` directly); gate behind `checkpoint:human-verify` if installed |

**Packages removed due to `[SLOP]` verdict:** none.
**Packages flagged as suspicious `[SUS]`:** `ragas`, `pytest` — planner must insert `checkpoint:human-verify` before any task that runs `pip install ragas` or `pip install pytest`. Note that `ragas` `0.4.4` and `pytest` `9.2.0` are flagged `[SUS]` by the automated seam solely because PyPI download telemetry is `null` (`unknown-downloads`) and `ragas 0.4.4` has a recent release timestamp (`too-new`), despite official upstream GitHub repositories (`vibrantlabsai/ragas`, `pytest-dev/pytest`). Recommended Phase 2 implementation avoids installing either package in Phase 2.

## Architecture Patterns

### System Architecture Diagram

```text
  PDF File (e.g., assets/Partially_Hybrid_PQC_Auth.pdf)
         │
         ▼
  src/ingestion.load_pdf()  ──► 1-indexed `page`, `source`, `file_name`
         │
         ▼
  src/ingestion.chunk_documents()  ──► `chunk_index`, `total_chunks` (1000/200 chars)
         │
         ▼
  [Deterministic Page-Stratified Sampler (seed)]
         ├──► single_hop_factual / technical_definition (1 chunk)
         └──► multi_context_reasoning (2–3 adjacent / cross-page chunks)
         │
         ▼
  [Rate-Limited Structured Gemini Generator]  ◄── src/config.is_api_key_configured()
    │  src/chain.get_llm(temperature=0.0).with_structured_output(QAPairSchema)
    │  • RPM pacing sleep between calls
    │  • Exponential backoff on 429 / 500 / 503 / RESOURCE_EXHAUSTED
    │  • Fallback across src/config.AVAILABLE_LLM_MODELS
    │
    ├──► [Error / Missing API Key] ──► Clear CLI/ValueError exit (no partial corrupt file)
    │
    ▼ [Grounding & Non-Empty Validation]
  JSONL Dataset + JSON Manifest (data/eval_datasets/<stem>_qa.jsonl & .meta.json)
         │
         ▼ (Consumed in Phase 3)
  Phase 3 RAGAS EvaluationDataset (maps `user_input`, `reference`, `reference_contexts`)
```

### Recommended Project Structure

```text
src/
├── config.py          # Add EVAL_DATASETS_DIR & synthetic QA generation defaults
├── ingestion.py       # Reuse load_pdf() & chunk_documents() unchanged
├── chain.py           # Reuse get_llm() unchanged
├── mcp_server.py      # Untouched
└── eval_dataset.py    # New: sampler, structured QA generator, retry/fallback, JSONL I/O, CLI
data/
├── chroma_db/         # Existing (gitignored)
├── uploads/           # Existing (gitignored)
└── eval_datasets/     # New: persisted synthetic QA JSONL + JSON metadata artifacts
tests/
├── test_sanity.py     # Existing offline sanity suite (keep passing)
└── test_eval_dataset.py # New: offline unit tests (sampling, schema, JSONL round-trip, key gate)
```

### Pattern 1: RAGAS-Aligned JSONL Record with Preserved Vidya Lineage
**What:** Persist one JSON object per line (`.jsonl`) combining RAGAS `SingleTurnSample` standard field names (`user_input`, `reference`, `reference_contexts`) `[CITED: docs.ragas.io]` with Vidya's required lineage fields (`sample_id`, `source`, `file_name`, `page`, `pages`, `chunk_index`, `chunk_indices`, `question_type`, `generation_model`, `seed`).
**When to use:** Always for `EVAL-02` output files so Phase 2 satisfies full auditable lineage and Phase 3 can load samples into `ragas.dataset_schema.SingleTurnSample` without re-generating data.
**Critical constraint:** `ragas.EvaluationDataset.from_jsonl()` validates strictly against `SingleTurnSample` fields (`user_input`, `response`, `retrieved_contexts`, `reference_contexts`, `reference`, `rubric`) and can reject unrecognized extra fields `[CITED: github.com/vibrantlabsai/ragas]`. Therefore, Phase 3 (or a helper `to_ragas_records()` in `src/eval_dataset.py`) should explicitly project `{user_input, reference, reference_contexts}` when constructing `SingleTurnSample` objects `[CITED: docs.ragas.io]`.

### Pattern 2: Deterministic Stratified Chunk Sampling
**What:** Partition chunks from `chunk_documents()` by 1-indexed `page` (or contiguous page windows) and select target chunk groups using `random.Random(seed)` (e.g., default `seed=42`) so repeated runs on the same PDF and config select the exact same source chunks.
**When to use:** Before invoking Gemini (`EVAL-01`, `EVAL-02` reproducibility).
**Why:** Prevents clustering all questions on pages 1–2 (abstract/intro) and ensures technical body sections (e.g., pages 3–18 of a 20-page PQC paper) are covered evenly. Also skips ultra-short/boilerplate chunks (e.g., `len(chunk.page_content.strip()) < min_chars`, such as reference-only tails) `[ASSUMED: min_chars threshold ~150 chars]`.

### Pattern 3: Grounded Structured Synthesis + Context Verbatim Preservation
**What:** Prompt Gemini (`temperature=0.0`) with the exact chunk text(s) and their `[Page X]` metadata, requesting a Pydantic-validated `GeneratedQAPair` (`question`, `reference_answer`, `question_type`, `supporting_quote`). Never let the LLM rewrite `reference_contexts`—always populate `reference_contexts` directly from `[doc.page_content for doc in selected_chunks]`.
**When to use:** Every LLM generation call (`D-01`, `D-02`).
**Why:** Guarantees `reference_contexts` are 100% verbatim source chunks and eliminates LLM truncation/paraphrasing drift in ground-truth contexts.

### Pattern 4: Free-Tier Rate-Limit Pacing & Model Fallback
**What:** Reuse Vidya's established exception-token checks (`"429"`, `"RESOURCE_EXHAUSTED"`, `"503"`, `"UNAVAILABLE"`, `"500"`, `"INTERNAL"` from `src/ingestion.py:121` and `app.py:519`) `[VERIFIED: src/ingestion.py:121]` `[VERIFIED: app.py:519]`, adding:
1. Inter-request pacing delay (e.g., `request_delay_seconds=6.5` default for Free Tier `<=10 RPM`, configurable via CLI/arg to `0.0` for paid tier/tests) `[ASSUMED]`.
2. Daily-quota detection (`"PerDay" in err_msg or "RequestsPerDay" in err_msg` `[VERIFIED: src/ingestion.py:232]`) to skip long 62s sleeps when daily quota is exhausted and instead fall back across `AVAILABLE_LLM_MODELS` (`["gemini-2.5-flash", "gemini-3-flash-preview", "gemini-flash-latest"]` `[VERIFIED: src/config.py:47-51]`).
3. Exponential backoff (`2 ** (attempt + 1)` or `min(65, ...)` seconds) on transient `429`/`500`/`503` errors.

### Anti-Patterns to Avoid
- **Using `ragas.testset.TestsetGenerator` blindly on Gemini Free Tier:** Causes `429 RESOURCE_EXHAUSTED` bursts and drops `page` / `chunk_index` when converted via `to_evaluation_dataset()` `[CITED: github.com/vibrantlabsai/ragas]`.
- **Re-implementing PDF loading or chunking in `src/eval_dataset.py`:** Violates `D-04`; always import `load_pdf` and `chunk_documents` from `src/ingestion.py`.
- **Allowing the LLM to generate or paraphrase `reference_contexts`:** Violates `D-01`; `reference_contexts` must come verbatim from the input `Document.page_content` objects.
- **Hardcoding `data/eval_datasets` or `"gemini-2.5-flash"` inside `src/eval_dataset.py`:** Violates `D-03`; define `EVAL_DATASETS_DIR` and generation defaults in `src/config.py`.
- **Silent fallback when `GEMINI_API_KEY` is missing:** Violates `D-05`; check `is_api_key_configured()` before any API call and exit/raise clearly.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| PDF parsing & 1-indexed page normalization | Custom `pypdf.PdfReader` wrapper | `src.ingestion.load_pdf()` `[VERIFIED: src/ingestion.py:31-57]` | Already normalizes `page = page_num + 1`, `file_name`, `source`, and checks `Path.exists()`. |
| Semantic chunking & chunk indices | Custom string slicer | `src.ingestion.chunk_documents()` `[VERIFIED: src/ingestion.py:60-101]` | Uses `DEFAULT_CHUNK_SIZE = 1000`, `DEFAULT_CHUNK_OVERLAP = 200`, and stamps `chunk_index` + `total_chunks`. |
| LLM initialization & API key resolution | Direct `genai.Client()` or `os.getenv("GEMINI_API_KEY")` | `src.chain.get_llm()` & `src.config.is_api_key_configured()` `[VERIFIED: src/chain.py:92-111]` `[VERIFIED: src/config.py:82-85]` | Enforces `DEFAULT_TEMPERATURE = 0.0`, legacy model aliases, and `GOOGLE_API_KEY` fallback. |
| JSON schema parsing via regex | Prompting "output JSON" + regex stripping markdown fences | `llm.with_structured_output(PydanticModel)` `[VERIFIED: langchain-google-genai 4.4.2]` | Native `json_schema` validation via Pydantic `2.14.1` eliminates malformed JSON parsing bugs. |

**Key insight:** Every ingestion, chunking, LLM config, and secret-gating building block already exists in `src/config.py`, `src/ingestion.py`, and `src/chain.py`. Phase 2 only needs to compose them into a deterministic sampler, grounded structured generator, rate-limit wrapper, and JSONL/JSON serializer.

## Common Pitfalls

### Pitfall 1: `EvaluationDataset.from_jsonl()` Rejecting Lineage Fields in Phase 3
**What goes wrong:** `ragas.EvaluationDataset.from_jsonl()` validates each row against `SingleTurnSample` and fails if unrecognized extra keys (`page`, `chunk_index`, `question_type`) are present `[CITED: github.com/vibrantlabsai/ragas]`.
**Why it happens:** `SingleTurnSample` defines a strict field set (`user_input`, `response`, `retrieved_contexts`, `reference_contexts`, `reference`, `rubric`) `[CITED: docs.ragas.io]`.
**How to avoid:** Store the full auditable record (RAGAS fields + lineage fields) in the canonical JSONL file (`EVAL-02`), AND include a clean projection helper (e.g., `load_qa_dataset()` / `to_ragas_single_turn_dicts()`) or document explicit `SingleTurnSample(...)` construction for Phase 3.
**Warning signs:** `ValidationError` mentioning `Extra inputs are not permitted` when calling `EvaluationDataset.from_jsonl()`.

### Pitfall 2: Exhausting Gemini Free Tier RPM/RPD During Generation
**What goes wrong:** Generating 20+ QA pairs back-to-back without pacing hits `5–10 RPM` limits (`429 RESOURCE_EXHAUSTED`) or exhausts `20–500 RPD` caps on preview/flash models `[CITED: ai.google.dev]`.
**Why it happens:** Even sequential calls complete in `<2s` each (~30 RPM), exceeding Free Tier RPM caps unless paced.
**How to avoid:** Sleep `request_delay_seconds` between requests (or generate 2–3 QA pairs per single multi-chunk call to cut total API calls by 2–3x), catch `429`/`503`/`RESOURCE_EXHAUSTED`, honor retry delays or exponential backoff, and fall back across `AVAILABLE_LLM_MODELS` `[VERIFIED: src/config.py:47-51]`. Also write partial/incremental progress or validate `--max-samples` defaults (e.g., default `12–15` samples for CLI quick runs).
**Warning signs:** Repeated `429 RESOURCE_EXHAUSTED` errors on chunk 6–10 during a run.

### Pitfall 3: Non-Deterministic Generation Breaking Reproducibility
**What goes wrong:** Re-running the generator on the same PDF produces wildly different questions/contexts across runs.
**Why it happens:** Unseeded `random` sampling, set iteration over unordered dicts, or `temperature > 0`.
**How to avoid:** Require explicit `seed` (default `42`), use `random.Random(seed)` over sorted chunks `(doc.metadata["page"], doc.metadata["chunk_index"])`, keep `temperature=DEFAULT_TEMPERATURE` (`0.0`), and record `seed`, `chunk_size`, `chunk_overlap`, and `generation_model` in the `.meta.json` manifest `[VERIFIED: src/config.py:60,65-66]`.
**Warning signs:** Diffing two runs with identical arguments shows different `chunk_indices` or `pages`.

### Pitfall 4: Reference / Bibliography Pages Generating Low-Value Questions
**What goes wrong:** Sampling chunks from pages 19–20 of academic PDFs (`assets/Partially_Hybrid_PQC_Auth.pdf`) yields citation lists ("12. NIST FIPS 203...") that produce trivial bibliographic questions ("Who wrote reference [12]?").
**Why it happens:** `PyPDFLoader` extracts bibliography and header/footer noise as normal chunks.
**How to avoid:** Filter out obvious low-signal chunks before sampling (e.g., minimum character length, alphanumeric ratio, or optional heuristic skipping dense `[1] ... [2] ...` bibliography chunks) while retaining exact original `page` and `chunk_index` on surviving chunks `[ASSUMED]`.
**Warning signs:** Generated questions asking about citation numbers or page headers instead of technical concepts.

### Pitfall 5: Windows Path Serialization in Metadata
**What goes wrong:** Using raw `str(Path(...))` in `source` introduces Windows backslashes (`assets\Partially_Hybrid_PQC_Auth.pdf`) that break cross-platform comparisons.
**Why it happens:** `Path` stringification is OS-dependent.
**How to avoid:** `src.ingestion.load_pdf()` already normalizes `doc.metadata["source"] = path_obj.name` and `doc.metadata["file_name"] = path_obj.name` `[VERIFIED: src/ingestion.py:54-55]`. Preserve those exact values; if recording relative repo path in the manifest, use `.as_posix()`.
**Warning signs:** Backslashes appearing in `source` or `file_name` JSONL fields.

## Code Examples

### Verified Existing Building Blocks in Repo

```python
# Source: src/config.py:13-16,46-51,60,65-66,82-85 [VERIFIED]
from src.config import (
    DATA_DIR,                # BASE_DIR / "data"
    DEFAULT_LLM_MODEL,       # _LEGACY_LLM_ALIASES.get(_raw_llm, _raw_llm) -> "gemini-2.5-flash"
    AVAILABLE_LLM_MODELS,    # ["gemini-2.5-flash", "gemini-3-flash-preview", "gemini-flash-latest"]
    DEFAULT_TEMPERATURE,     # 0.0
    DEFAULT_CHUNK_SIZE,      # 1000
    DEFAULT_CHUNK_OVERLAP,   # 200
    is_api_key_configured,   # bool check on get_active_api_key()
)

# Source: src/ingestion.py:31-101 [VERIFIED]
from src.ingestion import load_pdf, chunk_documents

pages = load_pdf("assets/Partially_Hybrid_PQC_Auth.pdf")
# Each Document has metadata["page"] (1-indexed), metadata["file_name"], metadata["source"]
chunks = chunk_documents(pages, chunk_size=DEFAULT_CHUNK_SIZE, chunk_overlap=DEFAULT_CHUNK_OVERLAP)
# Each chunk adds metadata["chunk_index"] (1-indexed) and metadata["total_chunks"]

# Source: src/chain.py:92-111 [VERIFIED]
from src.chain import get_llm

llm = get_llm(model_name=DEFAULT_LLM_MODEL, temperature=DEFAULT_TEMPERATURE)
```

### Proposed Phase 2 Structured Output + Lineage Pattern (`src/eval_dataset.py`)

```python
# Pattern verified via ChatGoogleGenerativeAI.with_structured_output signature [VERIFIED]
# and SingleTurnSample schema docs [CITED: docs.ragas.io]
from typing import List, Literal
from pydantic import BaseModel, Field

class _GeneratedQAItem(BaseModel):
    user_input: str = Field(
        description="Self-contained technical question answerable strictly from the provided excerpts."
    )
    reference: str = Field(
        description="Concise, factually grounded reference answer citing [Page X] strictly from the excerpts."
    )
    question_type: Literal[
        "single_hop_factual",
        "multi_context_reasoning",
        "technical_definition",
    ] = Field(description="Category of question generated.")

# Usage with deterministic LLM:
# structured_llm = llm.with_structured_output(_GeneratedQAItem, method="json_schema")
# result = structured_llm.invoke(prompt)
# Persist verbatim contexts from source Documents (never LLM-paraphrased):
# record = {
#     "sample_id": f"{file_stem}-q{idx:03d}",
#     "user_input": result.user_input,
#     "reference": result.reference,
#     "reference_contexts": [c.page_content for c in selected_chunks],
#     "question_type": result.question_type,
#     "source": selected_chunks[0].metadata["source"],
#     "file_name": selected_chunks[0].metadata["file_name"],
#     "page": selected_chunks[0].metadata["page"],
#     "pages": sorted({int(c.metadata["page"]) for c in selected_chunks}),
#     "chunk_index": selected_chunks[0].metadata["chunk_index"],
#     "chunk_indices": [int(c.metadata["chunk_index"]) for c in selected_chunks],
# }
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `ragas` v0.1 `TestsetGenerator.from_langchain(...)` with `critic_llm` | `ragas` v0.4 `KnowledgeGraph` + `default_transforms` + `llm_factory("...", provider="google", client=genai.Client())` or direct structured LLM generation | `ragas` 0.2–0.4 (`2024–2026`) | Old `from_langchain` API is deprecated/removed in `0.4.x`; `SingleTurnSample` uses `user_input`, `reference`, `reference_contexts` instead of `question`, `ground_truth`, `contexts` `[CITED: docs.ragas.io]`. |
| `google-generativeai` (`gemini-1.5-pro`) | `google-genai` (`2.33.0`) + `langchain-google-genai` (`4.4.2`) with `gemini-2.5-flash` | Phase 1 (`v0.4.0`) | Native `json_schema` structured outputs supported directly on `ChatGoogleGenerativeAI.with_structured_output()` `[VERIFIED: inspect.signature]`. |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Filtering out short or bibliography-heavy chunks (`min_chars ~ 150`) improves synthetic QA quality on academic PDFs like `assets/Partially_Hybrid_PQC_Auth.pdf` without losing technical coverage. | Architecture Patterns / Common Pitfalls | Minor: if threshold is too high, dense table/caption chunks on short pages could be skipped; mitigate by making `min_chunk_chars` configurable with fallback to all chunks if filtered pool is empty. |
| A2 | Default inter-request pacing delay of `~4–6.5s` between Gemini calls keeps generation within Free Tier `5–10 RPM` limits on `gemini-2.5-flash`. | Architecture Patterns / Common Pitfalls | Low: Google's Free Tier RPM/RPD caps vary dynamically per account/model `[CITED: ai.google.dev]`; mitigated by configurable `request_delay` + exponential backoff + `AVAILABLE_LLM_MODELS` fallback. |
| A3 | Generated JSONL datasets under `data/eval_datasets/` should be trackable in git (not excluded by `.gitignore`, unlike `data/chroma_db/` and `data/uploads/`). | Architecture Patterns / Security Domain | Low: if the user prefers generated datasets gitignored, adding `data/eval_datasets/` to `.gitignore` is a 1-line edit; planner should confirm or commit a small curated/generated reference dataset for Phase 3/4. |

## Open Questions

1. **Default sample count & git tracking for `data/eval_datasets/`**
   - What we know: `.gitignore` currently ignores `data/chroma_db/`, `data/uploads/`, and `*.pdf`, not `data/` generally `[VERIFIED: .gitignore:19-22]`.
   - What's unclear: Should Phase 2 commit a generated golden/synthetic dataset (e.g., `data/eval_datasets/Partially_Hybrid_PQC_Auth_qa.jsonl` with 12–15 samples) to git so Phase 3 & Phase 4 CI have a stable input artifact, or generate it on demand?
   - Recommendation: Make `output_path` configurable (defaulting to `EVAL_DATASETS_DIR / f"{pdf_path.stem}_qa.jsonl"` in `src/config.py`) and run a live verification against `assets/Partially_Hybrid_PQC_Auth.pdf` during Phase 2 execution.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python (`./venv/Scripts/python.exe`) | All Phase 2 code & tests | ✓ | `3.13.15` | — |
| `langchain-google-genai` + `langchain-core` + `pydantic` | Structured Gemini QA generation | ✓ | `4.4.2` / `1.7.0` / `2.14.1` | — |
| `pypdf` | PDF extraction via `src/ingestion.py` | ✓ | `6.21.2` | — |
| `assets/Partially_Hybrid_PQC_Auth.pdf` | Primary validation PDF (`20` pages, `165` chunks) | ✓ | `1,279,844` bytes | — |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` (`is_api_key_configured()`) | Live QA dataset generation | ✓ | Configured (`True`) | Offline mocked-LLM tests run without API key |
| `pytest` | Optional test runner | ✗ | — | Run test functions directly via `.\venv\Scripts\python.exe` (matches `tests/test_sanity.py`) |
| `ragas` | Deferred to Phase 3 (unless `TestsetGenerator` chosen) | ✗ | — | Direct structured Gemini generator (recommended) |

**Missing dependencies with no fallback:** None.
**Missing dependencies with fallback:** `pytest` is not installed in `./venv`, so tests can either execute via `python tests/test_eval_dataset.py` (matching `tests/test_sanity.py`) or `unittest` (stdlib) — no external install needed.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Standalone Python test runner (`tests/test_sanity.py`) + Python stdlib `unittest` (optional `pytest` if human-verified & installed) |
| Config file | None (`tests/test_sanity.py` executed directly via `.\venv\Scripts\python.exe tests\test_sanity.py` `[VERIFIED: tests/test_sanity.py:110-123]`) |
| Quick run command | `.\venv\Scripts\python.exe tests\test_sanity.py` |
| Full suite command | `.\venv\Scripts\python.exe tests\test_sanity.py; .\venv\Scripts\python.exe tests\test_eval_dataset.py` (or `.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"`) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| EVAL-01 | Deterministic page-stratified chunk sampling, missing-API-key guard (`is_api_key_configured`), structured QA generation with mocked LLM + `429` retry/model fallback | unit (offline) | `.\venv\Scripts\python.exe tests\test_eval_dataset.py` | ❌ Wave 0 |
| EVAL-02 | JSONL + metadata persistence retaining `user_input`, `reference`, `reference_contexts`, `source`, `file_name`, 1-indexed `page`/`pages`, `chunk_index`/`chunk_indices`, `question_type`, and RAGAS projection round-trip | unit (offline) | `.\venv\Scripts\python.exe tests\test_eval_dataset.py` | ❌ Wave 0 |
| EVAL-01, EVAL-02 | Live end-to-end generation on `assets/Partially_Hybrid_PQC_Auth.pdf` producing non-empty JSONL with valid 1-indexed pages (`1..20`) | smoke (live Gemini API) | `.\venv\Scripts\python.exe -m src.eval_dataset --pdf assets/Partially_Hybrid_PQC_Auth.pdf --num-samples 12` | ❌ Wave 0 |
| Regression | Existing chunking, prompt guardrails, MCP server, and hybrid BM25+RRF tests remain green | unit (offline) | `.\venv\Scripts\python.exe tests\test_sanity.py` | ✅ `tests/test_sanity.py` |

### Sampling Rate
- **Per task commit:** `.\venv\Scripts\python.exe tests\test_sanity.py; .\venv\Scripts\python.exe tests\test_eval_dataset.py`
- **Per wave merge:** Same full offline suite + CLI `--help` smoke check
- **Phase gate:** Full offline suite green + live generation run on `assets/Partially_Hybrid_PQC_Auth.pdf` verified before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `tests/test_eval_dataset.py` — offline unit tests covering `EVAL-01` and `EVAL-02` (mocked LLM structured output, `429` retry/fallback, missing API key error, deterministic sampling with `seed`, JSONL schema & 1-indexed page/chunk lineage preservation).
- [ ] Optional CLI verification of `python -m src.eval_dataset --help` without API key configured.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | Single-tenant API key auth only (`GEMINI_API_KEY` / `GOOGLE_API_KEY`) |
| V3 Session Management | no | CLI/batch module; no sessions |
| V4 Access Control | yes | Gate all Gemini calls with `src.config.is_api_key_configured()` (`D-05`); validate input/output file paths via `pathlib.Path` |
| V5 Input Validation | yes | Pydantic v2 schema validation on LLM structured outputs; `Path.exists()` check in `load_pdf()`; CLI arg bounds (`num_samples > 0`, valid PDF extension) |
| V6 Cryptography | no | No custom crypto (PDF domain happens to discuss PQC, not app crypto) |

### Known Threat Patterns for Python CLI + LLM Generation

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Secret leakage in persisted JSONL/JSON metadata or error tracebacks | Information Disclosure | Never serialize `api_key` into `.meta.json` or JSONL records; never log `.env` contents; rely on `src.config.get_active_api_key()` |
| Prompt injection inside PDF text manipulating structured QA output | Tampering | Bind strict Pydantic schema (`with_structured_output`), copy `reference_contexts` verbatim from source `Document`s rather than LLM output, and validate `pages`/`chunk_indices` from source `Document.metadata` |
| Path traversal via CLI `--pdf` / `--output` arguments | Tampering | Resolve paths cleanly with `pathlib.Path` and verify input PDF existence before reading |

## Sources

### Primary (HIGH confidence)
- Repository source files read directly: `src/config.py`, `src/ingestion.py`, `src/chain.py`, `src/mcp_server.py`, `app.py`, `tests/test_sanity.py`, `tests/check_gemini_quota.py`, `requirements.txt`, `.gitignore`
- Local runtime verification in `./venv`: `Python 3.13.15`, `pip list`, `pip index versions ragas pytest`, `pip install --dry-run ragas`, `pip install --dry-run pytest`, `src.ingestion` execution on `assets/Partially_Hybrid_PQC_Auth.pdf`, `inspect.signature(ChatGoogleGenerativeAI.with_structured_output)`

### Secondary (MEDIUM confidence)
- [docs.ragas.io](https://docs.ragas.io) (via verified web search) — `SingleTurnSample`, `EvaluationDataset.from_jsonl()`, `TestsetGenerator`, `KnowledgeGraph`, `default_transforms`, `llm_factory`
- [github.com/vibrantlabsai/ragas](https://github.com/vibrantlabsai/ragas) (via verified web search) — `pyproject.toml` dependencies, `429 RESOURCE_EXHAUSTED` concurrency issues with Gemini, `EvaluationDataset.from_jsonl()` extra-field validation behavior
- [ai.google.dev](https://ai.google.dev) (via verified web search) — Gemini Free Tier RPM/TPM/RPD project-level limits
- [python.langchain.com](https://python.langchain.com) (via verified web search) — `ChatGoogleGenerativeAI.with_structured_output()` at `temperature=0.0`

### Tertiary (LOW confidence)
- Operational tuning defaults (`min_chunk_chars ~ 150`, default `request_delay ~ 4.0–6.5s`) — marked `[ASSUMED]` in Assumptions Log for planner confirmation.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — directly verified installed packages, dry-run PyPI resolution, and method signatures in `./venv`.
- Architecture: HIGH — directly grounded in Vidya's existing `src/config.py`, `src/ingestion.py`, `src/chain.py`, and `02-CONTEXT.md` constraints.
- Pitfalls: HIGH — verified `SingleTurnSample` schema constraints, Gemini Free Tier rate-limit failure modes, and PDF chunk distribution on `assets/Partially_Hybrid_PQC_Auth.pdf`.

**Research date:** 2026-12-06
**Valid until:** 2027-01-05 (30 days; check `ragas` / `langchain-google-genai` releases if upgrading)
