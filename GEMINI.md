# Vidya — Project Instructions (`GEMINI.md`)

This file defines mandatory engineering constraints and GSD documentation synchronization rules for all AI agents working in this repository.

## 1. Core Engineering Constraints

- **Zero Hallucination:** `temperature` must remain `0.0` for all RAG and evaluation synthesis calls; answers must cite `[Page X]` or emit the explicit insufficient-context fallback.
- **Module Boundaries:** Keep Streamlit UI in `app.py` (following `dev/UI_RULES.md`), ingestion/vectorstore management in `src/ingestion.py`, retrieval/chain logic in `src/chain.py`, MCP tools in `src/mcp_server.py`, evaluation modules in `src/eval_*.py`, and centralized constants/paths in `src/config.py`.
- **Secrets & Data Hygiene:** Never commit `.env`, API keys (`AIza...`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`), `data/chroma_db/`, or `data/eval_chroma_db/`. Always gate GenAI/RAGAS calls with `is_api_key_configured()`, and redact credential patterns in persisted logs or reports.
- **Atomic & Strict Persistence:** Persist evaluation datasets and reports atomically (`_atomic_write_text`) in UTF-8 with `allow_nan=False`.

## 2. Mandatory GSD Phase & Milestone Documentation Sync

In this repository, **Phases** are work units inside a **Release Milestone (`v0.X.Y`)** (e.g., `v0.4.0` = Phase 1; `v0.5.0` = Phases 2–4). At the completion of **every GSD phase** (during phase close-out / verification) and **every milestone** (`/gsd-complete-milestone`):

1. **Update `dev/CHANGELOG.md`:**
   - Add a dated phase entry under `## [Unreleased]` (or promote to a versioned release heading `## [X.Y.Z] — YYYY-MM-DD` on milestone completion) in Keep a Changelog format.
   - Document Added/Changed/Fixed modules, CLI flags, test counts, and key empirical metrics/commits.
2. **Update `dev/SRS.md`:**
   - Update the Version Baseline / Last Synced header, Requirement statuses (`Implemented` vs. `Planned`), System Architecture module table (if new modules were added), and Section 5 Milestone & Phase Summary table.
   - Keep `dev/SRS.md` checklist-free; track release history in `dev/CHANGELOG.md` and task checklists in `.planning/`.
3. **Commit Together:** Include `dev/CHANGELOG.md` and `dev/SRS.md` in the phase/milestone completion commit (or a dedicated `docs(phase-XX): sync SRS and CHANGELOG` commit).

## 3. Git Commit & Windows Sandbox Protocol

- On Windows, the default terminal sandbox grants read-only/traverse access to `.git/` (`Permission denied` on `.git/index.lock`).
- Because sandboxed subagents cannot write `.git/index.lock`, the coordinator agent MUST run `git add` and `git commit` with `BypassSandbox: true` after each completed plan, wave, and phase/milestone close-out (including `dev/CHANGELOG.md` and `dev/SRS.md` syncs) so commits remain granular and automatic across sessions.

## 4. CLI Session Output
- Show me the chain of thought used for problem solving, the steps taken, so i understand the tech used, what is the method to debug and to create