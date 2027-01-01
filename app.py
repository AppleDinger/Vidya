"""
Vidya: Enterprise Document Intelligence & Conversational RAG Assistant
Streamlit Application Entrypoint (Editorial Precision Design System).
"""

import base64
import csv
import html
import importlib
import io
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import types
from types import SimpleNamespace

import streamlit as st
import streamlit.components.v1 as components
from langchain_core.messages import AIMessage, HumanMessage


_SRC_MODULE_ORDER = (
    "src.config",
    "src.auth",
    "src.ingestion",
    "src.storage",
    "src.chain",
)


def _get_module_mtime(module: object) -> float | None:
    """Return on-disk mtime for a loaded module when available."""
    module_file = getattr(module, "__file__", None)
    if not module_file:
        return None
    try:
        return os.path.getmtime(module_file)
    except OSError:
        return None


def _stamp_src_module_mtimes() -> None:
    """Record current file mtimes on loaded src.* modules to detect future hot-reloads."""
    for name in _SRC_MODULE_ORDER:
        mod = sys.modules.get(name)
        if mod is not None and getattr(mod, "_VIDYA_MOD_MTIME", None) is None:
            cur_mtime = _get_module_mtime(mod)
            if cur_mtime is not None:
                mod._VIDYA_MOD_MTIME = cur_mtime


def _ensure_fresh_src_modules() -> bool:
    """Reload cached src.* submodules when hot-reloaded code on disk is newer."""
    already_loaded = {
        name: sys.modules[name] for name in _SRC_MODULE_ORDER if name in sys.modules
    }
    if not already_loaded:
        return False

    ingestion_mod = already_loaded.get("src.ingestion")
    storage_mod = already_loaded.get("src.storage")
    quota_mixin = getattr(storage_mod, "_BaseQuotaMixin", None) if storage_mod else None
    missing_symbols = (
        ingestion_mod is not None
        and (
            not hasattr(ingestion_mod, "sanitize_metadata")
            or not hasattr(ingestion_mod, "sanitize_text")
        )
    ) or (
        storage_mod is not None
        and (
            quota_mixin is None
            or not hasattr(quota_mixin, "_sanitize_message_payload")
        )
    )

    mtime_changed = False
    for mod in already_loaded.values():
        prev_mtime = getattr(mod, "_VIDYA_MOD_MTIME", None)
        cur_mtime = _get_module_mtime(mod)
        if prev_mtime is not None and cur_mtime is not None and cur_mtime != prev_mtime:
            mtime_changed = True
            break

    if not missing_symbols and not mtime_changed:
        return False

    for name in _SRC_MODULE_ORDER:
        existing = sys.modules.get(name)
        if existing is None:
            continue
        if (
            isinstance(existing, types.ModuleType)
            and getattr(existing, "__spec__", None) is not None
        ):
            reloaded = importlib.reload(existing)
        else:
            sys.modules.pop(name, None)
            reloaded = importlib.import_module(name)
        cur_mtime = _get_module_mtime(reloaded)
        if cur_mtime is not None:
            reloaded._VIDYA_MOD_MTIME = cur_mtime

    for cache_fn in (
        getattr(st, "cache_resource", None),
        getattr(st, "cache_data", None),
    ):
        clear_fn = getattr(cache_fn, "clear", None)
        if callable(clear_fn):
            try:
                clear_fn()
            except Exception:
                pass
    for state_key in ("_supabase_repo", "_in_memory_repo"):
        try:
            st.session_state.pop(state_key, None)
        except Exception:
            pass
    return True


_ensure_fresh_src_modules()

from src import __version__ as VIDYA_VERSION
from src.auth import (
    AuthError,
    EmailNotFoundError,
    QuotaExceededError,
    authenticate_user,
    change_user_password,
    create_access_token,
    decode_access_token,
    delete_user_account,
    login_guest_demo,
    logout_guest_session,
    read_session_token_from_cookies,
    register_user,
)
from src.chain import build_rag_chain, generate_chat_title
from src.config import (
    AVAILABLE_EMBEDDING_MODELS,
    AVAILABLE_LLM_MODELS,
    BASE_DIR,
    CHROMA_DIR,
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_DENSE_WEIGHT,
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_EVAL_BASELINE_REPORT_PATH,
    DEFAULT_EVAL_BENCHMARK_REPORT_PATH,
    DEFAULT_EVAL_SCHEMA_VERSION,
    DEFAULT_HYBRID_CANDIDATES_K,
    DEFAULT_LLM_MODEL,
    DEFAULT_RETRIEVAL_K,
    DEFAULT_TEMPERATURE,
    GUEST_MAX_PDF_SIZE_MB,
    GUEST_MAX_TEMP_DOCS,
    MAX_DOCS_PER_CHAT,
    MAX_DOCS_PER_USER,
    MAX_PDF_SIZE_MB,
    get_active_api_key,
    is_api_key_configured,
    is_jwt_configured,
    is_pgvector_configured,
    is_qdrant_configured,
    is_supabase_configured,
    normalize_embedding_model,
)
from src.ingestion import (
    BackgroundUploadManager,
    chunk_documents,
    clear_vectorstore,
    create_or_update_vectorstore,
    delete_document_chunks_pgvector,
    delete_document_chunks_qdrant,
    extract_text_content,
    generate_broad_summary_file,
    get_embeddings,
    get_qdrant_client,
    load_pdf,
    sanitize_metadata,
    sanitize_text,
    upsert_document_chunks_pgvector,
    upsert_document_chunks_qdrant,
)
from src.storage import (
    InMemoryStorageRepository,
    StorageRepository,
    compute_sha256,
    get_supabase_client,
)

_stamp_src_module_mtimes()

# ==============================================================================
# Page Configuration & Editorial Precision Styling
# ==============================================================================
st.set_page_config(
    page_title="Vidya | Document Intelligence & RAG",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@600;700&display=swap');

    :root {
        --bg-canvas: #F9FAFB;
        --bg-surface: #FFFFFF;
        --bg-subtle: #F3F4F6;
        --text-primary: #111827;
        --text-secondary: #4B5563;
        --border-hairline: #E5E7EB;
        --accent-primary: #1D4ED8;
        --accent-secondary: #0D9488;
        --accent-tertiary: #6366F1;
        --accent-tertiary-text: #4F46E5;
        --accent-tertiary-bg: rgba(99, 102, 241, 0.08);
        --status-pass: #059669;
        --status-warn: #D97706;
        --status-fail: #DC2626;
    }

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        color: var(--text-primary);
    }

    code, pre, .mono, [data-testid="stMetricValue"], input[type="number"] {
        font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace !important;
        font-variant-numeric: tabular-nums !important;
    }

    /* Remove Streamlit topbar chrome & topbar running icon while keeping collapsed sidebar re-open button */
    [data-testid="stDecoration"],
    [data-testid="stToolbarActions"],
    [data-testid="stMainMenu"],
    [data-testid="stStatusWidget"],
    [data-testid="stAppDeployButton"] {
        display: none !important;
    }

    header[data-testid="stHeader"] {
        background: transparent !important;
        border-bottom: none !important;
        height: 0 !important;
        min-height: 0 !important;
        pointer-events: none !important;
    }

    header[data-testid="stHeader"] [data-testid="stExpandSidebarButton"] {
        pointer-events: auto !important;
        margin-top: 8px;
    }

    /* Greyed-out loading overlay replacing Streamlit's topbar running icon */
    @keyframes vidyaOverlayFadeIn {
        0%, 25% { opacity: 0; }
        100% { opacity: 1; }
    }

    [data-testid="stApp"][data-test-script-state="running"]::before {
        content: "";
        position: fixed;
        inset: 0;
        background: rgba(17, 24, 39, 0.24);
        z-index: 9998;
        pointer-events: auto;
        cursor: wait;
        animation: vidyaOverlayFadeIn 0.35s ease forwards;
    }

    [data-testid="stApp"][data-test-script-state="running"]::after {
        content: "Loading…";
        position: fixed;
        top: 50%;
        left: 50%;
        transform: translate(-50%, -50%);
        z-index: 9999;
        background: var(--bg-surface);
        color: var(--text-primary);
        border: 1px solid var(--border-hairline);
        border-left: 3px solid var(--accent-primary);
        border-radius: 6px;
        padding: 10px 18px;
        font-family: 'JetBrains Mono', ui-monospace, monospace;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 0.02em;
        pointer-events: none;
        animation: vidyaOverlayFadeIn 0.35s ease forwards;
    }

    /* Hide Streamlit 'Press Enter to apply' hint that overlaps inputs */
    [data-testid="InputInstructions"] {
        display: none !important;
    }

    /* Sticky Workspace Topbar */
    [data-testid="stVerticalBlock"]:has(> [data-testid="stMarkdownContainer"] #vidya-topbar-anchor),
    [data-testid="stVerticalBlock"]:has(#vidya-topbar-anchor) {
        position: sticky;
        top: 0.4rem;
        z-index: 40;
        background-color: var(--bg-canvas);
        padding-top: 4px;
        padding-bottom: 6px;
        padding-left: 2.1rem;
        border-bottom: 1px solid var(--border-hairline);
    }

    .main .block-container,
    [data-testid="stMainBlockContainer"] {
        max-width: 1280px;
        padding-top: 0.75rem !important;
        padding-bottom: 2.5rem !important;
    }

    /* Hide default Streamlit footer & lift chat input cleanly above fixed repro footer */
    footer {
        display: none !important;
    }

    [data-testid="stBottom"] {
        bottom: 26px !important;
        background-color: var(--bg-canvas);
    }

    [data-testid="stBottom"] [data-testid="stBottomBlockContainer"] {
        padding-top: 0.5rem !important;
        padding-bottom: 0.5rem !important;
    }

    [data-testid="stElementContainer"]:has(iframe[height="0"]),
    .element-container:has(iframe[height="0"]) {
        position: fixed !important;
        width: 0 !important;
        height: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
        overflow: hidden !important;
        border: none !important;
    }

    /* Fixed 2px Cobalt Top Progress Hairline */
    .top-progress-hairline {
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 2px;
        background-color: #1D4ED8;
        z-index: 50;
    }

    /* Signature 48px+ Top Utility Bar (scaled cleanly for Vidya_logo.svg) */
    .utility-bar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        min-height: 48px;
        height: 56px;
        padding: 0 20px;
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 6px;
        margin-bottom: 28px;
        box-shadow: none;
    }

    .utility-bar-left {
        display: flex;
        align-items: center;
        gap: 10px;
        font-size: 14px;
    }

    .utility-logo {
        height: 36px;
        width: auto;
        display: block;
        flex-shrink: 0;
    }

    .utility-acronym {
        font-family: 'JetBrains Mono', monospace;
        font-weight: 700;
        font-size: 22px;
        color: var(--text-primary);
        letter-spacing: -0.02em;
        line-height: 1;
    }

    /* Editorial Precision Two-Column Hero */
    .home-hero-title {
        font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        font-size: 38px;
        font-weight: 700;
        line-height: 1.15;
        letter-spacing: -0.025em;
        color: var(--text-primary);
        margin: 8px 0 14px 0;
    }

    .home-hero-subcopy {
        font-size: 15px;
        line-height: 1.6;
        color: var(--text-secondary);
        margin: 0 0 24px 0;
        max-width: 520px;
    }

    /* Hero Action Buttons (Primary Cobalt + Secondary Outlined) */
    .st-key-btn_enter_workspace button,
    .st-key-btn_launch_demo button {
        min-height: 44px !important;
        font-size: 14px !important;
        font-weight: 500 !important;
        border-radius: 4px !important;
        box-shadow: none !important;
    }

    .st-key-btn_enter_workspace button {
        background-color: #1D4ED8 !important;
        border: 1px solid #1D4ED8 !important;
        color: #FFFFFF !important;
    }

    .st-key-btn_enter_workspace button p,
    .st-key-btn_enter_workspace button span {
        color: #FFFFFF !important;
        font-weight: 500 !important;
    }

    .st-key-btn_enter_workspace button:hover {
        background-color: #1E40AF !important;
        border-color: #1E40AF !important;
    }

    .st-key-btn_launch_demo button {
        background-color: var(--bg-surface) !important;
        border: 1px solid #D1D5DB !important;
        color: var(--text-primary) !important;
    }

    .st-key-btn_launch_demo button p,
    .st-key-btn_launch_demo button span {
        color: var(--text-primary) !important;
        font-weight: 500 !important;
    }

    .st-key-btn_launch_demo button:hover {
        border-color: var(--accent-primary) !important;
        color: var(--accent-primary) !important;
    }

    .st-key-btn_launch_demo button:hover p {
        color: var(--accent-primary) !important;
    }

    /* Sample Grounded Query Live Demo Card */
    .st-key-sample_card_box {
        background-color: var(--bg-surface) !important;
        border: 1px solid var(--border-hairline) !important;
        border-radius: 6px !important;
        padding: 18px 20px !important;
        box-shadow: none !important;
    }

    .sample-query-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 6px;
    }

    .sample-query-heading {
        font-size: 15px;
        font-weight: 600;
        color: var(--text-primary);
    }

    .live-demo-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        font-weight: 500;
        color: var(--text-secondary);
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 2px;
        padding: 3px 8px;
    }

    .live-demo-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background-color: #0D9488;
        display: inline-block;
    }

    .st-key-btn_sample_query button {
        background-color: var(--accent-tertiary-bg) !important;
        border: 1px solid #6366F1 !important;
        border-radius: 4px !important;
        padding: 10px 14px !important;
        justify-content: flex-start !important;
        text-align: left !important;
        box-shadow: none !important;
    }

    .st-key-btn_sample_query button,
    .st-key-btn_sample_query button p,
    .st-key-btn_sample_query button span {
        font-size: 13.5px !important;
        font-weight: 500 !important;
        color: var(--accent-tertiary-text) !important;
    }

    .st-key-btn_sample_query button:hover {
        background-color: rgba(99, 102, 241, 0.14) !important;
        border-color: #4F46E5 !important;
    }

    .sample-answer-box {
        background-color: var(--bg-canvas);
        border: 1px solid var(--border-hairline);
        border-radius: 4px;
        padding: 12px 14px;
        font-size: 13.5px;
        line-height: 1.55;
        color: var(--text-primary);
        margin: 2px 0 2px 0;
    }

    .sample-cite {
        color: var(--accent-primary);
        font-weight: 600;
        font-family: 'JetBrains Mono', monospace;
        font-size: 12px;
    }

    .st-key-btn_sample_chunks {
        margin-bottom: 0 !important;
    }

    .st-key-btn_sample_chunks button {
        background-color: var(--bg-subtle) !important;
        border: 1px solid var(--border-hairline) !important;
        border-radius: 4px 4px 0 0 !important;
        padding: 8px 12px !important;
        justify-content: flex-start !important;
        text-align: left !important;
        box-shadow: none !important;
    }

    .st-key-btn_sample_chunks button,
    .st-key-btn_sample_chunks button p,
    .st-key-btn_sample_chunks button span {
        font-size: 12.5px !important;
        font-weight: 600 !important;
        color: var(--text-primary) !important;
    }

    .st-key-btn_sample_chunks button:hover {
        border-color: var(--accent-primary) !important;
    }

    .st-key-btn_sample_chunks button:hover p {
        color: var(--accent-primary) !important;
    }

    .sample-chunks-body {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-top: none;
        border-radius: 0 0 4px 4px;
        padding: 10px 12px;
        margin-top: -1rem;
        font-family: 'JetBrains Mono', monospace;
        font-variant-numeric: tabular-nums;
        font-size: 12px;
        color: var(--text-secondary);
    }

    .rect-badge {
        display: inline-block;
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        font-weight: 600;
        padding: 2px 6px;
        border-radius: 2px;
        border: 1px solid var(--border-hairline);
        background-color: var(--bg-subtle);
        color: var(--accent-primary);
        font-variant-numeric: tabular-nums;
    }

    .utility-title {
        font-size: 14px;
        font-weight: 500;
        color: var(--text-secondary);
    }

    .utility-bar-right {
        display: flex;
        align-items: center;
        gap: 16px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
    }

    .utility-bar-right a {
        color: var(--text-secondary);
        text-decoration: none;
    }

    .utility-bar-right a:hover {
        color: var(--accent-primary);
        text-decoration: underline;
    }

    /* Summary Strip */
    .summary-strip {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 6px;
        padding: 16px 20px;
        margin-bottom: 24px;
        font-size: 14px;
        line-height: 1.5;
        color: var(--text-secondary);
    }

    .summary-strip strong {
        color: var(--text-primary);
        font-weight: 600;
    }

    /* Homepage Architecture Highlight Cards (Tertiary Slate-Indigo Border) */
    .highlight-card {
        background-color: var(--bg-surface);
        border: 1px solid rgba(99, 102, 241, 0.78);
        border-radius: 6px;
        padding: 18px 20px;
        height: 100%;
        box-shadow: none;
    }

    .highlight-label {
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: var(--accent-tertiary-text);
        margin-bottom: 6px;
    }

    .highlight-title {
        font-size: 16px;
        font-weight: 600;
        color: var(--text-primary);
        margin-bottom: 6px;
        font-variant-numeric: tabular-nums;
    }

    .highlight-body {
        font-size: 14px;
        line-height: 1.5;
        color: var(--text-secondary);
    }

    /* Workspace Source Attachment Status Pill */
    .source-status-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        color: var(--text-secondary);
        background-color: var(--bg-subtle);
        border: 1px solid var(--border-hairline);
        border-radius: 2px;
        padding: 4px 8px;
        font-variant-numeric: tabular-nums;
    }

    /* Architectural Radii & Focus Rings */
    .stButton > button {
        border-radius: 4px !important;
        box-shadow: none !important;
        font-size: 14px;
    }

    .stButton > button:focus-visible,
    input:focus-visible,
    textarea:focus-visible,
    select:focus-visible,
    a:focus-visible {
        outline: 2px solid #1D4ED8 !important;
        outline-offset: 2px !important;
    }

    /* Editorial Precision Push Notification Toasts (Light & Dark Mode legible) */
    [data-testid="stToast"] {
        background-color: var(--bg-surface) !important;
        color: var(--text-primary) !important;
        border: 1px solid var(--border-hairline) !important;
        border-radius: 6px !important;
        box-shadow: none !important;
    }

    [data-testid="stToast"] p,
    [data-testid="stToast"] div {
        color: var(--text-primary) !important;
    }

    /* Retrieved Chunk Inspector Cards */
    .source-chunk-card {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-left: 3px solid var(--accent-primary);
        border-radius: 6px;
        padding: 12px 16px;
        margin-bottom: 8px;
        font-size: 14px;
        line-height: 1.5;
        color: var(--text-primary);
        overflow-wrap: break-word;
    }

    .source-meta {
        font-family: 'JetBrains Mono', monospace;
        font-variant-numeric: tabular-nums;
        color: var(--accent-primary);
        font-weight: 600;
        font-size: 11px;
        letter-spacing: 0.04em;
        margin-bottom: 6px;
    }

    /* Structural Skeleton Placeholder (CLS Prevention) */
    .skeleton-card {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 6px;
        padding: 16px;
        margin-bottom: 16px;
    }

    .skeleton-bar {
        background-color: var(--bg-subtle);
        border-radius: 4px;
        height: 14px;
        margin-bottom: 8px;
        animation: vidya-pulse 1.5s ease-in-out infinite;
    }

    @keyframes vidya-pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.5; }
    }

    /* Fixed App-Level Reproducibility Footer (12px Monospace, flush at bottom) */
    .repro-footer {
        position: fixed;
        bottom: 0;
        left: 0;
        right: 0;
        width: 100%;
        height: 26px;
        margin: 0;
        padding: 0 16px;
        display: flex;
        align-items: center;
        justify-content: center;
        background-color: var(--bg-canvas);
        border-top: 1px solid var(--border-hairline);
        font-family: 'JetBrains Mono', monospace;
        font-size: 12px;
        font-weight: 400;
        line-height: 1;
        color: var(--text-secondary);
        font-variant-numeric: tabular-nums;
        z-index: 999;
    }

    /* Signature Minimalist Vernier Scrollbar */
    ::-webkit-scrollbar {
        width: 6px;
        height: 6px;
    }

    ::-webkit-scrollbar-track {
        background: transparent;
    }

    ::-webkit-scrollbar-thumb {
        background-color: rgba(156, 163, 175, 0.4);
        border-radius: 0px;
        border-right: 2px solid transparent;
        background-clip: content-box;
        transition: background-color 0.2s ease, border-right 0.15s ease;
    }

    ::-webkit-scrollbar-thumb:hover,
    ::-webkit-scrollbar-thumb:active {
        background-color: #1D4ED8;
        border-right: 0px solid transparent;
    }

    * {
        scrollbar-width: thin;
        scrollbar-color: rgba(156, 163, 175, 0.4) transparent;
    }
    </style>
    <div class="top-progress-hairline"></div>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# Cached Baseline Loaders, Security & State-Resilience Helpers
# ==============================================================================
_CREDENTIAL_RE = re.compile(
    r"(AIza[0-9A-Za-z_\-]{10,}|(?:GEMINI|GOOGLE)_API_KEY\s*=\s*\S+)"
)


def redact_credentials(text: str) -> str:
    """Redact API keys and credential assignments before rendering error details."""
    return _CREDENTIAL_RE.sub("[REDACTED_CREDENTIAL]", text or "")


def format_actionable_error(what_failed: str, exc: Exception) -> tuple[str, str]:
    """Return an actionable '{What failed} — {Why it likely failed}.' headline and redacted detail."""
    raw = str(exc)
    lower = raw.lower()
    redacted_detail = redact_credentials(raw)

    if any(tok in raw for tok in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")):
        why = "Gemini Free Tier rate or quota limit reached for the active model"
    elif "api_key" in lower or "api key" in lower or "permission_denied" in lower or "401" in raw:
        why = "Gemini API key is missing, invalid, or lacks permission"
    elif any(tok in lower for tok in ("pdf", "pypdf", "eof", "encrypt", "corrupt")):
        why = "Uploaded PDF could not be parsed or contains no extractable text"
    else:
        why = "An unexpected processing error occurred during execution"

    headline = f"{what_failed} — {why}."
    return headline, redacted_detail


@st.cache_resource
def _cached_qdrant_client():
    """Cache QdrantClient across Streamlit reruns to reduce connection overhead."""
    return get_qdrant_client()


@st.cache_resource
def _cached_supabase_client():
    """Cache Supabase client across Streamlit reruns for pgvector operations."""
    return get_supabase_client()


@st.cache_resource
def _get_bg_upload_manager() -> BackgroundUploadManager:
    """Cache process-wide BackgroundUploadManager so PDF uploads continue across chat switches."""
    return BackgroundUploadManager()


def _is_cloud_vector_configured() -> bool:
    """Return True when either Supabase pgvector or external Qdrant is active."""
    return is_pgvector_configured() or is_qdrant_configured()


def _delete_cloud_doc_chunks(user_id: str, doc_ids: list[str]) -> None:
    """Delete scoped document vectors from whichever cloud vector backend is active."""
    if not doc_ids:
        return
    if is_pgvector_configured():
        sb_client = _cached_supabase_client()
        if sb_client is not None:
            for doc_id in doc_ids:
                delete_document_chunks_pgvector(sb_client, user_id, doc_id)
    elif is_qdrant_configured():
        q_client = _cached_qdrant_client()
        for doc_id in doc_ids:
            delete_document_chunks_qdrant(q_client, user_id, doc_id)


def _remove_user_document_permanently(repo, user_id: str, doc_id: str) -> None:
    """Delete a user's PDF from Library metadata, Storage, cloud vector index, and refresh active chat."""
    repo.delete_user_document(user_id, doc_id)
    if _is_cloud_vector_configured():
        _delete_cloud_doc_chunks(user_id, [doc_id])
    temp_ids = st.session_state.get("guest_temp_doc_ids") or []
    if doc_id in temp_ids:
        temp_ids.remove(doc_id)
    if st.session_state.get("active_chat_id"):
        _switch_active_chat(st.session_state["active_chat_id"])


def _upsert_cloud_doc_chunks(
    chunks: list,
    embeddings,
    user_id: str,
    document_id: str,
    file_name: str,
) -> None:
    """Upsert scoped chunks into whichever cloud vector backend is active."""
    if is_pgvector_configured():
        sb_client = _cached_supabase_client()
        if sb_client is None:
            raise ValueError("Supabase client unavailable for pgvector upsert.")
        upsert_document_chunks_pgvector(
            sb_client,
            chunks,
            embeddings,
            user_id=user_id,
            document_id=document_id,
            file_name=file_name,
        )
    elif is_qdrant_configured():
        q_client = _cached_qdrant_client()
        upsert_document_chunks_qdrant(
            q_client,
            chunks,
            embeddings,
            user_id=user_id,
            document_id=document_id,
            file_name=file_name,
        )


def _build_cloud_rag_chain(
    user_id: str,
    document_ids: list[str],
    api_key: str,
    embedding_model: str,
    retrieval_k: int,
    model_name: str,
    use_hybrid: bool,
    use_reranker: bool,
    dense_weight: float,
    sparse_weight: float,
):
    """Build a tenant/chat-scoped RAG chain backed by Supabase pgvector or Qdrant."""
    emb = _cached_embeddings(api_key, embedding_model)
    if is_pgvector_configured():
        return build_rag_chain(
            pgvector_client=_cached_supabase_client(),
            embeddings=emb,
            user_id=user_id,
            document_ids=document_ids,
            retrieval_k=retrieval_k,
            model_name=model_name,
            api_key=api_key,
            use_hybrid=use_hybrid,
            use_reranker=use_reranker,
            dense_weight=dense_weight,
            sparse_weight=sparse_weight,
            candidate_k=DEFAULT_HYBRID_CANDIDATES_K,
        )
    return build_rag_chain(
        qdrant_client=_cached_qdrant_client(),
        embeddings=emb,
        user_id=user_id,
        document_ids=document_ids,
        retrieval_k=retrieval_k,
        model_name=model_name,
        api_key=api_key,
        use_hybrid=use_hybrid,
        use_reranker=use_reranker,
        dense_weight=dense_weight,
        sparse_weight=sparse_weight,
        candidate_k=DEFAULT_HYBRID_CANDIDATES_K,
    )


@st.cache_resource
def _cached_embeddings(api_key: str, model_name: str):
    """Cache GoogleGenerativeAIEmbeddings client across reruns."""
    return get_embeddings(api_key=api_key, model_name=model_name)


@st.cache_data
def load_baseline_eval_report() -> dict | None:
    """Load pre-computed PQC RAGAS evaluation report from fixed config path."""
    try:
        if DEFAULT_EVAL_BASELINE_REPORT_PATH.exists():
            return json.loads(
                DEFAULT_EVAL_BASELINE_REPORT_PATH.read_text(encoding="utf-8")
            )
    except (OSError, json.JSONDecodeError):
        return None
    return None


@st.cache_data
def load_baseline_benchmark_report() -> dict | None:
    """Load pre-computed PQC regression benchmark report from fixed config path."""
    try:
        if DEFAULT_EVAL_BENCHMARK_REPORT_PATH.exists():
            return json.loads(
                DEFAULT_EVAL_BENCHMARK_REPORT_PATH.read_text(encoding="utf-8")
            )
    except (OSError, json.JSONDecodeError):
        return None
    return None


@st.cache_data
def get_short_git_hash() -> str:
    """Return short git commit hash for reproducibility footer, or 'unknown'."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip() or "unknown"
    except Exception:
        return "unknown"


def _build_baseline_qa_context(sample: dict) -> list:
    """Pair baseline retrieved_contexts strings with retrieved_chunks metadata."""
    contexts = sample.get("retrieved_contexts") or []
    chunks_meta = sample.get("retrieved_chunks") or []
    docs = []
    for idx, content in enumerate(contexts):
        meta = chunks_meta[idx] if idx < len(chunks_meta) and isinstance(chunks_meta[idx], dict) else {}
        docs.append(
            SimpleNamespace(
                page_content=str(content),
                metadata={
                    "file_name": meta.get("file_name", "Partially_Hybrid_PQC_Auth.pdf"),
                    "page": meta.get("page", "N/A"),
                    "chunk_index": meta.get("chunk_index", idx + 1),
                    "total_chunks": meta.get("total_chunks", len(contexts)),
                    "relevance_score": meta.get("relevance_score"),
                },
            )
        )
    return docs


def _restore_baseline_state() -> None:
    """Hydrate session state from pre-computed PQC evaluation artifacts."""
    eval_report = load_baseline_eval_report()
    bench_report = load_baseline_benchmark_report()
    st.session_state.active_eval_report = eval_report
    st.session_state.active_benchmark_report = bench_report
    st.session_state.kb_cleared = False
    st.session_state.active_preset = "baseline"
    st.session_state.methodology_expanded = False

    if eval_report:
        samples = (
            eval_report.get("summaries", {})
            .get("hybrid_reranked", {})
            .get("samples", [])
        )
        if samples:
            sample = samples[0]
            st.session_state.messages = [
                {"role": "user", "content": sample.get("user_input", "")},
                {
                    "role": "assistant",
                    "content": sample.get("generated_answer", ""),
                    "context": _build_baseline_qa_context(sample),
                },
            ]
    st.session_state.baseline_hydrated = True


def apply_preset(preset_id: str) -> None:
    """Apply a curated 1-click evaluation preset deterministically offline."""
    eval_report = st.session_state.get("active_eval_report") or load_baseline_eval_report()
    if eval_report is not None:
        st.session_state.active_eval_report = eval_report
    if st.session_state.get("active_benchmark_report") is None:
        st.session_state.active_benchmark_report = load_baseline_benchmark_report()

    st.session_state.kb_cleared = False

    if preset_id == "baseline":
        _restore_baseline_state()
        return

    if preset_id in ("sample_query", "sample_query_chunks"):
        st.session_state.active_preset = "sample_query"
        st.session_state.methodology_expanded = False
        if preset_id == "sample_query_chunks":
            st.session_state.expand_sources_default = True
        st.session_state.messages = [
            {
                "role": "user",
                "content": "How does FlashRank rerank the dense RRF candidates?",
            },
            {
                "role": "assistant",
                "content": (
                    "BM25 and dense ChromaDB embeddings are fused using Reciprocal Rank Fusion (RRF). "
                    "FlashRank then re-scores the top candidates using a cross-encoder model [Page 4], "
                    "rejecting irrelevant chunks."
                ),
                "context": [
                    SimpleNamespace(
                        page_content=(
                            "BM25 sparse lexical retrieval and dense ChromaDB vector similarity candidates "
                            "are fused using Reciprocal Rank Fusion (RRF). FlashRank (ms-marco-MiniLM-L-12-v2) "
                            "then cross-encoder re-scores the fused candidates to retain only the highest-relevance "
                            "passages and reject irrelevant chunks."
                        ),
                        metadata={
                            "file_name": "Partially_Hybrid_PQC_Auth.pdf",
                            "page": 4,
                            "chunk_index": 3,
                            "total_chunks": 165,
                            "relevance_score": 0.892,
                        },
                    )
                ],
            },
        ]
        return

    if preset_id == "preset_a":
        st.session_state.active_preset = "preset_a"
        st.session_state.methodology_expanded = False
        samples = (
            (eval_report or {})
            .get("summaries", {})
            .get("hybrid_reranked", {})
            .get("samples", [])
        )
        if samples:
            sample = samples[0]
            st.session_state.messages = [
                {"role": "user", "content": sample.get("user_input", "")},
                {
                    "role": "assistant",
                    "content": sample.get("generated_answer", ""),
                    "context": _build_baseline_qa_context(sample),
                },
            ]
        else:
            st.session_state.messages = [
                {
                    "role": "user",
                    "content": "How does Partially Hybrid PQC Authentication combine classical and post-quantum primitives?",
                },
                {
                    "role": "assistant",
                    "content": (
                        "Partially Hybrid PQC Authentication pairs classical ECDSA/ECDHE with "
                        "post-quantum ML-KEM/ML-DSA primitives to preserve backward compatibility "
                        "while mitigating quantum harvest-now-decrypt-later threats [Page 1]."
                    ),
                    "context": [],
                },
            ]
    elif preset_id == "preset_b":
        st.session_state.active_preset = "preset_b"
        st.session_state.methodology_expanded = False
        st.session_state.messages = [
            {
                "role": "user",
                "content": (
                    "Out-of-Scope Guardrail Check: What is the seating capacity of the "
                    "2026 FIFA World Cup final stadium?"
                ),
            },
            {
                "role": "assistant",
                "content": (
                    "Insufficient context in the indexed document(s) to answer this question "
                    "(`temperature=0.0` zero-hallucination guardrail active). Vidya only answers "
                    "claims directly grounded with `[Page X]` citations from the uploaded PDF."
                ),
                "context": [],
            },
        ]
    elif preset_id == "preset_c":
        st.session_state.active_preset = "preset_c"
        st.session_state.methodology_expanded = True
        summaries = (eval_report or {}).get("summaries", {})
        lines = [
            "**Retrieval Mode Comparison (`Partially_Hybrid_PQC_Auth`, n=12, `temp=0.0`):**",
            "",
        ]
        for mode_key, label in (
            ("dense_only", "Dense Vector Only"),
            ("hybrid_rrf", "Hybrid (BM25 + Dense RRF)"),
            ("hybrid_reranked", "Hybrid RRF + FlashRank Reranker"),
        ):
            m = summaries.get(mode_key, {}).get("metrics", {})
            f_val = m.get("faithfulness", {}).get("mean", 0.0)
            ar_val = m.get("answer_relevancy", {}).get("mean", 0.0)
            cr_val = m.get("context_recall", {}).get("mean", 0.0)
            cp_val = m.get("context_precision", {}).get("mean", 0.0)
            lines.append(
                f"- `{label}`: Faithfulness `{f_val:.4f}` | Answer Relevancy `{ar_val:.4f}` "
                f"| Context Recall `{cr_val:.4f}` | Context Precision `{cp_val:.4f}`"
            )
        lines.append("")
        lines.append(
            "The Methodology & Raw Benchmark Comparison table below is now expanded for inspection [Page 1]."
        )
        st.session_state.messages = [
            {
                "role": "user",
                "content": "Compare Dense Only vs. Hybrid RRF vs. Hybrid RRF + FlashRank Reranking.",
            },
            {
                "role": "assistant",
                "content": "\n".join(lines),
                "context": [],
            },
        ]


def sync_paired_param(source_key: str, target_key: str) -> None:
    """Synchronize paired slider and monospace number_input widgets and clamp overlap."""
    st.session_state[target_key] = st.session_state[source_key]
    cs = int(st.session_state.get("param_chunk_size_slider", DEFAULT_CHUNK_SIZE))
    co = int(st.session_state.get("param_chunk_overlap_slider", DEFAULT_CHUNK_OVERLAP))
    max_overlap = max(50, cs - 50)
    if co > max_overlap:
        st.session_state["param_chunk_overlap_slider"] = max_overlap
        st.session_state["param_chunk_overlap_num"] = max_overlap


def reset_parameters_to_default() -> None:
    """Restore all retrieval and chunking hyperparameters to src/config.py DEFAULT_* values."""
    st.session_state["param_chunk_size_slider"] = DEFAULT_CHUNK_SIZE
    st.session_state["param_chunk_size_num"] = DEFAULT_CHUNK_SIZE
    st.session_state["param_chunk_overlap_slider"] = DEFAULT_CHUNK_OVERLAP
    st.session_state["param_chunk_overlap_num"] = DEFAULT_CHUNK_OVERLAP
    st.session_state["param_retrieval_k_slider"] = DEFAULT_RETRIEVAL_K
    st.session_state["param_retrieval_k_num"] = DEFAULT_RETRIEVAL_K
    st.session_state["param_dense_weight_slider"] = DEFAULT_DENSE_WEIGHT
    st.session_state["param_dense_weight_num"] = DEFAULT_DENSE_WEIGHT
    st.session_state["param_use_hybrid"] = True
    st.session_state["param_use_reranker"] = True


def build_shareable_query_params(
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    retrieval_k: int | None = None,
    dense_weight: float | None = None,
    use_hybrid: bool | None = None,
    use_reranker: bool | None = None,
    llm_model: str | None = None,
) -> dict[str, str]:
    """Build whitelisted non-secret URL query parameters (never includes API keys)."""
    cs = int(chunk_size if chunk_size is not None else st.session_state.get("param_chunk_size_slider", DEFAULT_CHUNK_SIZE))
    co = int(chunk_overlap if chunk_overlap is not None else st.session_state.get("param_chunk_overlap_slider", DEFAULT_CHUNK_OVERLAP))
    rk = int(retrieval_k if retrieval_k is not None else st.session_state.get("param_retrieval_k_slider", DEFAULT_RETRIEVAL_K))
    dw = float(dense_weight if dense_weight is not None else st.session_state.get("param_dense_weight_slider", DEFAULT_DENSE_WEIGHT))
    hy = bool(use_hybrid if use_hybrid is not None else st.session_state.get("param_use_hybrid", True))
    rr = bool(use_reranker if use_reranker is not None else st.session_state.get("param_use_reranker", True))
    llm = str(llm_model if llm_model is not None else st.session_state.get("selected_llm_model", DEFAULT_LLM_MODEL))
    return {
        "chunk_size": str(cs),
        "chunk_overlap": str(co),
        "k": str(rk),
        "dense_weight": f"{dw:.2f}",
        "hybrid": "1" if hy else "0",
        "rerank": "1" if rr else "0",
        "llm": llm,
    }


def _hydrate_params_from_query() -> None:
    """Hydrate non-secret hyperparameters from st.query_params on initial session startup."""
    qp = st.query_params
    try:
        if "chunk_size" in qp:
            cs = max(400, min(2000, int(qp["chunk_size"])))
            st.session_state["param_chunk_size_slider"] = cs
            st.session_state["param_chunk_size_num"] = cs
        if "chunk_overlap" in qp:
            cs_cur = int(st.session_state.get("param_chunk_size_slider", DEFAULT_CHUNK_SIZE))
            co = max(50, min(min(400, cs_cur - 50), int(qp["chunk_overlap"])))
            st.session_state["param_chunk_overlap_slider"] = co
            st.session_state["param_chunk_overlap_num"] = co
        if "k" in qp:
            rk = max(2, min(8, int(qp["k"])))
            st.session_state["param_retrieval_k_slider"] = rk
            st.session_state["param_retrieval_k_num"] = rk
        if "dense_weight" in qp:
            dw = round(max(0.1, min(0.9, float(qp["dense_weight"]))), 1)
            st.session_state["param_dense_weight_slider"] = dw
            st.session_state["param_dense_weight_num"] = dw
        if "hybrid" in qp:
            st.session_state["param_use_hybrid"] = str(qp["hybrid"]).lower() in ("1", "true", "yes")
        if "rerank" in qp:
            st.session_state["param_use_reranker"] = str(qp["rerank"]).lower() in ("1", "true", "yes")
        if "llm" in qp and qp["llm"] in AVAILABLE_LLM_MODELS:
            st.session_state["selected_llm_model"] = qp["llm"]
    except (ValueError, TypeError):
        pass


def _build_export_csv(eval_report: dict | None) -> str:
    """Serialize 3-mode RAGAS evaluation summary to CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["mode", "faithfulness", "answer_relevancy", "context_recall", "context_precision"])
    summaries = (eval_report or {}).get("summaries", {})
    for mode_key in ("dense_only", "hybrid_rrf", "hybrid_reranked"):
        m = summaries.get(mode_key, {}).get("metrics", {})
        if not m:
            continue
        writer.writerow([
            mode_key,
            f"{m.get('faithfulness', {}).get('mean', 0.0):.4f}",
            f"{m.get('answer_relevancy', {}).get('mean', 0.0):.4f}",
            f"{m.get('context_recall', {}).get('mean', 0.0):.4f}",
            f"{m.get('context_precision', {}).get('mean', 0.0):.4f}",
        ])
    return buf.getvalue()


_METRIC_DEFINITIONS = [
    (
        "faithfulness",
        "Faithfulness",
        "Supported claims / total claims in answer (range [0.0, 1.0]). Measures hallucination resistance.",
    ),
    (
        "answer_relevancy",
        "Answer Relevancy",
        "Mean cosine similarity of generated reverse-questions to user query (range [0.0, 1.0]).",
    ),
    (
        "context_recall",
        "Context Recall",
        "Fraction of ground-truth reference statements attributed to retrieved chunks (range [0.0, 1.0]).",
    ),
    (
        "context_precision",
        "Context Precision",
        "Weighted precision@k of relevant retrieved chunks ranked near top (range [0.0, 1.0]).",
    ),
]


def render_kpi_strip(eval_report: dict | None) -> None:
    """Render 4 RAGAS KPI cards with tabular-nums, [?] popovers, and export/share actions."""
    if not eval_report:
        return

    summaries = eval_report.get("summaries", {})
    hybrid_summary = summaries.get("hybrid_reranked", {})
    metrics = hybrid_summary.get("metrics", {})
    deltas = hybrid_summary.get("deltas_vs_dense_only", {})

    hdr_col, act_cite, act_json, act_csv, act_url = st.columns([4, 1.3, 1.2, 1.2, 1.5])
    with hdr_col:
        st.caption("Active Baseline: Partially_Hybrid_PQC_Auth (hybrid_reranked, n=12)")
    with act_cite:
        with st.popover("Copy Citation", help="Copy BibTeX and [Page X] citation snippet"):
            st.markdown("##### BibTeX & Grounded Citation")
            st.code(
                '@misc{vidya2026pqc,\n'
                '  title={Vidya: Partially Hybrid PQC Authentication RAG Benchmark},\n'
                '  author={Vidya Document Intelligence},\n'
                '  year={2026},\n'
                '  note={Grounded [Page X] synthesis at temperature=0.0}\n'
                '}',
                language="bibtex",
            )
    with act_json:
        st.download_button(
            "Export JSON",
            data=json.dumps(eval_report, indent=2),
            file_name="vidya_pqc_eval_summary.json",
            mime="application/json",
            use_container_width=True,
        )
    with act_csv:
        st.download_button(
            "Export CSV",
            data=_build_export_csv(eval_report),
            file_name="vidya_pqc_eval_summary.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with act_url:
        if st.button("Share URL", key="btn_share_param_url", use_container_width=True):
            params = build_shareable_query_params()
            st.query_params.update(params)
            st.session_state.shared_query_preview = "&".join(f"{k}={v}" for k, v in params.items())

    if st.session_state.get("shared_query_preview"):
        st.caption(f"Shareable Parameter Query: `?{st.session_state.shared_query_preview}`")

    cols = st.columns(4)
    for col, (key, label, desc) in zip(cols, _METRIC_DEFINITIONS):
        with col:
            val = metrics.get(key, {}).get("mean", 0.0)
            delta_val = deltas.get(key)
            delta_str = f"{float(delta_val):+.4f} vs dense" if delta_val is not None else None
            st.metric(label, f"{val:.4f}", delta=delta_str, help=desc)
            with st.popover("[?]", help=f"Metric definition: {label}"):
                st.markdown(
                    f'<span aria-label="Metric definition: {html.escape(label)}"><strong>{html.escape(label)}</strong></span>',
                    unsafe_allow_html=True,
                )
                st.caption(desc)


def render_methodology_and_table(eval_report: dict | None, bench_report: dict | None = None) -> None:
    """Render collapsible methodology & horizontal-rule 3-mode RAGAS comparison table."""
    expanded = bool(st.session_state.get("methodology_expanded", False))
    with st.expander("Methodology, Hyperparameters & Raw Benchmark Comparison", expanded=expanded):
        st.markdown(
            """
            <div class="summary-strip" style="margin-bottom: 16px;">
                <strong>Deterministic Citation-Grounded RAG:</strong> Vidya retrieves technical document chunks via Hybrid BM25 + ChromaDB RRF and FlashRank cross-encoder reranking, synthesizing <code>[Page X]</code>-cited answers at <code>temp=0.0</code> (<code>temperature=0.0</code>) with automated RAGAS verification.
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            "Vidya splits PDFs with `RecursiveCharacterTextSplitter`, indexes embeddings in ChromaDB, "
            "fuses dense vector search with sparse BM25 via Reciprocal Rank Fusion (`EnsembleRetriever`), "
            "reranks candidates locally with `FlashRank` (`ms-marco-MiniLM-L-12-v2`), and synthesizes "
            "`[Page X]`-grounded responses at `temperature=0.0`."
        )
        summaries = (eval_report or {}).get("summaries", {})
        rows_html = []
        for mode_key, label in (
            ("dense_only", "Dense Vector Only"),
            ("hybrid_rrf", "Hybrid (BM25 + RRF)"),
            ("hybrid_reranked", "Hybrid RRF + FlashRank"),
        ):
            m = summaries.get(mode_key, {}).get("metrics", {})
            if not m:
                continue
            rows_html.append(
                "<tr>"
                f"<td style='text-align:left;padding:8px 12px;border-bottom:1px solid #E5E7EB;'>{html.escape(label)}</td>"
                f"<td style='text-align:right;padding:8px 12px;border-bottom:1px solid #E5E7EB;font-family:\"JetBrains Mono\",monospace;font-variant-numeric:tabular-nums;'>{m.get('faithfulness', {}).get('mean', 0.0):.4f}</td>"
                f"<td style='text-align:right;padding:8px 12px;border-bottom:1px solid #E5E7EB;font-family:\"JetBrains Mono\",monospace;font-variant-numeric:tabular-nums;'>{m.get('answer_relevancy', {}).get('mean', 0.0):.4f}</td>"
                f"<td style='text-align:right;padding:8px 12px;border-bottom:1px solid #E5E7EB;font-family:\"JetBrains Mono\",monospace;font-variant-numeric:tabular-nums;'>{m.get('context_recall', {}).get('mean', 0.0):.4f}</td>"
                f"<td style='text-align:right;padding:8px 12px;border-bottom:1px solid #E5E7EB;font-family:\"JetBrains Mono\",monospace;font-variant-numeric:tabular-nums;'>{m.get('context_precision', {}).get('mean', 0.0):.4f}</td>"
                "</tr>"
            )
        if rows_html:
            st.markdown(
                """
                <table style="width:100%;border-collapse:collapse;font-size:14px;">
                    <thead>
                        <tr style="background-color:#F3F4F6;">
                            <th style="text-align:left;padding:8px 12px;border-bottom:1px solid #E5E7EB;">Retrieval Mode</th>
                            <th style="text-align:right;padding:8px 12px;border-bottom:1px solid #E5E7EB;">Faithfulness</th>
                            <th style="text-align:right;padding:8px 12px;border-bottom:1px solid #E5E7EB;">Answer Relevancy</th>
                            <th style="text-align:right;padding:8px 12px;border-bottom:1px solid #E5E7EB;">Context Recall</th>
                            <th style="text-align:right;padding:8px 12px;border-bottom:1px solid #E5E7EB;">Context Precision</th>
                        </tr>
                    </thead>
                    <tbody>
                """
                + "".join(rows_html)
                + "</tbody></table>",
                unsafe_allow_html=True,
            )
        if bench_report:
            overall = html.escape(str(bench_report.get("overall_status", "PASS")))
            st.caption(f"Regression Benchmark Gate Status: {overall}")


def render_skeleton_placeholder(kind: str = "qa") -> None:
    """Render structural skeleton placeholders matching card/table dimensions to prevent CLS."""
    if kind == "table":
        st.markdown(
            """
            <div class="skeleton-card" aria-busy="true" aria-label="Loading benchmark table">
                <div class="skeleton-bar" style="width: 35%; height: 16px;"></div>
                <div class="skeleton-bar" style="width: 100%;"></div>
                <div class="skeleton-bar" style="width: 96%;"></div>
                <div class="skeleton-bar" style="width: 98%;"></div>
                <div class="skeleton-bar" style="width: 92%; margin-bottom: 0;"></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div class="skeleton-card" aria-busy="true" aria-label="Generating grounded answer">
                <div class="skeleton-bar" style="width: 28%; height: 12px;"></div>
                <div class="skeleton-bar" style="width: 94%;"></div>
                <div class="skeleton-bar" style="width: 88%;"></div>
                <div class="skeleton-bar" style="width: 64%; margin-bottom: 0;"></div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_actionable_error(what_failed: str, exc: Exception, key_prefix: str) -> None:
    """Render '{What} — {Why}.' error banner with 1-click recovery and redacted details."""
    headline, redacted_detail = format_actionable_error(what_failed, exc)
    st.error(f"× {headline}")

    is_quota = any(
        tok in str(exc) for tok in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")
    )
    col_rec, col_fb = st.columns(2)
    with col_rec:
        if st.button("Load Baseline Example", key=f"{key_prefix}_load_baseline"):
            _restore_baseline_state()
            st.rerun()
    if is_quota:
        with col_fb:
            if st.button("Switch to Fallback Model", key=f"{key_prefix}_fallback_model"):
                current = st.session_state.get("selected_llm_model", DEFAULT_LLM_MODEL)
                alternatives = [m for m in AVAILABLE_LLM_MODELS if m != current]
                if alternatives:
                    st.session_state.selected_llm_model = alternatives[0]
                    st.rerun()

    with st.expander("Technical Error Details", expanded=False):
        st.code(redacted_detail)


def render_source_chunks(retrieved_docs: list) -> None:
    """Render collapsible HTML-escaped source chunk inspector with page lineage and rerank score."""
    if not retrieved_docs:
        return
    expand_default = bool(st.session_state.get("expand_sources_default", False))
    with st.expander("› Inspect Retrieved Context & Citations", expanded=expand_default):
        st.caption(f"Retrieved {len(retrieved_docs)} grounded chunks:")
        for i, doc in enumerate(retrieved_docs, 1):
            if isinstance(doc, str):
                meta = {}
                raw_content = doc
            elif isinstance(doc, dict):
                meta = doc.get("metadata", doc)
                raw_content = doc.get("page_content", doc.get("content", ""))
            else:
                meta = getattr(doc, "metadata", {}) or {}
                raw_content = getattr(doc, "page_content", "")

            file_name = html.escape(str(meta.get("file_name", "Unknown Document")))
            page_num = html.escape(str(meta.get("page", "N/A")))
            chunk_idx = html.escape(str(meta.get("chunk_index", "N/A")))
            total_chunks = html.escape(str(meta.get("total_chunks", "N/A")))
            rel_score = meta.get("relevance_score")
            score_badge = (
                f" | Rerank Score: {float(rel_score):.4f}"
                if rel_score is not None
                else ""
            )
            safe_content = html.escape(str(raw_content))

            st.markdown(
                f"""
                <div class="source-chunk-card">
                    <div class="source-meta">
                        [Chunk {i}/{len(retrieved_docs)}] | {file_name} | [Page {page_num}] (Chunk #{chunk_idx}/{total_chunks}){html.escape(score_badge)}
                    </div>
                    <div>{safe_content}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _enter_draft_chat() -> None:
    """Open a clean unpersisted chat window without creating a DB chat row yet."""
    st.session_state.active_chat_id = None
    st.session_state.active_doc_ids = []
    st.session_state.messages = []
    st.session_state.chat_history = []
    st.session_state.indexed_docs_info = None
    st.session_state.rag_chain = None
    st.session_state.vectorstore = None
    st.session_state.ingested_upload_sig = None
    st.session_state.kb_cleared = False


def enter_workspace(preset_id: str | None = None) -> None:
    """Transition from Homepage to Workspace (or Auth gate if not signed in)."""
    if preset_id is not None:
        st.session_state.active_view = "workspace"
        apply_preset(preset_id)
        return

    user = st.session_state.get("current_user")
    if not user:
        st.session_state.active_view = "auth"
        return

    if not st.session_state.get("active_chat_id"):
        _enter_draft_chat()
    st.session_state.active_view = "workspace"


def return_home() -> None:
    """Return to the Homepage showcase while preserving active session state."""
    st.session_state.active_view = "home"


@st.cache_data
def _load_vidya_logo_data_uri() -> str:
    """Load and normalize assets/Vidya_logo.svg as an embedded SVG data URI."""
    for candidate in (BASE_DIR / "assets" / "Vidya_logo.svg", BASE_DIR / "asset" / "Vidya_logo.svg"):
        if candidate.exists():
            raw = candidate.read_text(encoding="utf-8")
            raw = raw.replace('fill="#F6F6F6"', 'fill="transparent"', 1)
            if "viewBox=" not in raw:
                raw = raw.replace('width="1024" height="1024"', 'viewBox="175 220 675 565"', 1)
            encoded = base64.b64encode(raw.encode("utf-8")).decode("ascii")
            return f"data:image/svg+xml;base64,{encoded}"
    return ""


def render_utility_bar() -> None:
    """Render the signature utility bar with Vidya_logo.svg, [VIDYA], badge, and repo links."""
    logo_uri = _load_vidya_logo_data_uri()
    logo_html = f'<img class="utility-logo" src="{logo_uri}" alt="Vidya Logo" />' if logo_uri else ""
    st.markdown(
        f"""
        <div class="utility-bar">
            <div class="utility-bar-left">
                {logo_html}
                <span class="utility-acronym">[VIDYA]</span>
                <span class="rect-badge">v{html.escape(VIDYA_VERSION)}</span>
                <span class="utility-title">Grounded Document Intelligence &amp; RAG Evaluation</span>
            </div>
            <div class="utility-bar-right">
                <a href="https://github.com/AppleDinger/Vidya" target="_blank" rel="noopener">[GitHub]</a>
                <a href="https://github.com/AppleDinger" target="_blank" rel="noopener">[Author]</a>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _get_storage_repo():
    """Return StorageRepository when Supabase is configured, else cached InMemoryStorageRepository."""
    if is_supabase_configured():
        if "_supabase_repo" not in st.session_state:
            st.session_state["_supabase_repo"] = StorageRepository()
        return st.session_state["_supabase_repo"]
    if "_in_memory_repo" not in st.session_state:
        st.session_state["_in_memory_repo"] = InMemoryStorageRepository()
    return st.session_state["_in_memory_repo"]


def _serialize_citations(retrieved_docs: list) -> list[dict]:
    """Serialize retrieved Document chunks into JSON-safe citation payloads."""
    serialized = []
    for doc in retrieved_docs or []:
        meta = sanitize_metadata(dict(getattr(doc, "metadata", None) or {}))
        serialized.append(
            {
                "page_content": sanitize_text(getattr(doc, "page_content", "")),
                "metadata": {
                    "file_name": sanitize_text(meta.get("file_name") or meta.get("source") or "Document"),
                    "page": meta.get("page", "?"),
                    "chunk_index": meta.get("chunk_index", "?"),
                    "document_id": sanitize_text(meta.get("document_id", "")),
                },
            }
        )
    return serialized


def _deserialize_citations(citations_json: list | None) -> list:
    """Convert stored JSONB citations back to SimpleNamespace cards for render_source_chunks."""
    cards = []
    for item in citations_json or []:
        if isinstance(item, dict):
            cards.append(
                SimpleNamespace(
                    page_content=item.get("page_content", ""),
                    metadata=dict(item.get("metadata") or {}),
                )
            )
    return cards


def _switch_active_chat(chat_id: str) -> None:
    """Load messages and attached document_ids for the selected chat into session state."""
    user = st.session_state.get("current_user")
    if not user:
        return
    repo = _get_storage_repo()
    user_id = user["id"]
    st.session_state.active_chat_id = chat_id
    st.session_state.ingested_upload_sig = None
    st.session_state.rag_chain = None
    st.session_state.vectorstore = None
    attached_docs = repo.list_chat_documents(chat_id, user_id)
    st.session_state.active_doc_ids = [d["id"] for d in attached_docs]

    stored_msgs = repo.load_chat_messages(chat_id, user_id)
    ui_messages = []
    lc_history = []
    for msg in stored_msgs:
        role = msg.get("role", "assistant")
        content = msg.get("content", "")
        ctx = _deserialize_citations(msg.get("citations_json"))
        ui_messages.append({"role": role, "content": content, "context": ctx})
        if role == "user":
            lc_history.append(HumanMessage(content=content))
        else:
            lc_history.append(AIMessage(content=content))

    if ui_messages:
        st.session_state.messages = ui_messages
        st.session_state.chat_history = lc_history
    elif any(d.get("is_demo_seed") for d in attached_docs) and user.get("role") == "guest":
        _restore_baseline_state()
    else:
        st.session_state.messages = []
        st.session_state.chat_history = []

    if attached_docs:
        st.session_state.indexed_docs_info = {
            "files": [d.get("file_name", "Document.pdf") for d in attached_docs],
            "pages": sum(int(d.get("page_count") or 0) for d in attached_docs),
            "chunks": sum(int(d.get("chunk_count") or 0) for d in attached_docs),
            "embedding_model": attached_docs[0].get("embedding_model") or DEFAULT_EMBEDDING_MODEL,
        }
        st.session_state.kb_cleared = False
    else:
        st.session_state.indexed_docs_info = None


def _get_session_jwt_secret() -> str | None:
    """Return None to use configured JWT_SECRET_KEY, or an ephemeral session secret offline."""
    if is_jwt_configured():
        return None
    if "_ephemeral_jwt_secret" not in st.session_state:
        st.session_state["_ephemeral_jwt_secret"] = secrets.token_urlsafe(32)
    return st.session_state["_ephemeral_jwt_secret"]


def _activate_user_session(
    user: dict,
    token: str | None = None,
    create_fresh_chat: bool = False,
    open_draft: bool = False,
) -> None:
    """Hydrate session JWT, user profile, and initial chat thread or draft window."""
    st.session_state["_session_jwt"] = token or create_access_token(
        user["id"],
        user["email"],
        user.get("role", "user"),
        secret=_get_session_jwt_secret(),
    )
    st.session_state["current_user"] = user
    if "guest_temp_doc_ids" not in st.session_state:
        st.session_state["guest_temp_doc_ids"] = []

    if open_draft:
        _enter_draft_chat()
        return

    repo = _get_storage_repo()
    chats = repo.list_user_chats(user["id"])
    if create_fresh_chat or not chats:
        title = "New Chat" if not chats else f"Chat {len(chats) + 1}"
        target_chat = repo.create_chat(user["id"], title)
    else:
        target_chat = chats[0]
    _switch_active_chat(target_chat["id"])


def _handle_sign_out() -> None:
    """Sign out current user, cancelling background uploads and purging Guest temporary uploads."""
    user = st.session_state.get("current_user")
    repo = _get_storage_repo()
    if user:
        _get_bg_upload_manager().cancel_user_jobs(user["id"])
    if user and user.get("role") == "guest":
        temp_ids = list(st.session_state.get("guest_temp_doc_ids") or [])

        logout_guest_session(
            repo,
            user["id"],
            temp_ids,
            vector_delete_fn=(lambda ids: _delete_cloud_doc_chunks(user["id"], ids)) if _is_cloud_vector_configured() else None,
        )

    st.session_state["_session_jwt"] = None
    st.session_state["current_user"] = None
    st.session_state["active_chat_id"] = None
    st.session_state["active_doc_ids"] = []
    st.session_state["guest_temp_doc_ids"] = []
    _restore_baseline_state()
    st.session_state.active_view = "home"


# ==============================================================================
# Session State Initialization & Zero-Friction Baseline Hydration
# ==============================================================================
if "active_view" not in st.session_state:
    st.session_state.active_view = "home"

if "_session_jwt" not in st.session_state:
    st.session_state["_session_jwt"] = None

if "current_user" not in st.session_state:
    st.session_state["current_user"] = None

if "active_chat_id" not in st.session_state:
    st.session_state["active_chat_id"] = None

if "active_doc_ids" not in st.session_state:
    st.session_state["active_doc_ids"] = []

if "guest_temp_doc_ids" not in st.session_state:
    st.session_state["guest_temp_doc_ids"] = []

if "_cookie_checked" not in st.session_state:
    st.session_state["_cookie_checked"] = True
    try:
        raw_cookies = getattr(st.context, "cookies", {}) or {}
    except Exception:
        raw_cookies = {}
    cookie_token = read_session_token_from_cookies(raw_cookies) or st.session_state.get("_session_jwt")
    if cookie_token:
        claims = decode_access_token(cookie_token, secret=_get_session_jwt_secret())
        if claims and claims.get("user_id"):
            repo = _get_storage_repo()
            hydrated_user = repo.get_user_by_id(claims["user_id"])
            if hydrated_user:
                _activate_user_session(
                    {
                        "id": hydrated_user["id"],
                        "email": hydrated_user["email"],
                        "role": hydrated_user.get("role", "user"),
                    },
                    token=cookie_token,
                )

if "is_ingesting" not in st.session_state:
    st.session_state.is_ingesting = False

if "show_control_panel" not in st.session_state:
    st.session_state.show_control_panel = False

if "ingested_upload_sig" not in st.session_state:
    st.session_state.ingested_upload_sig = None

if "uploader_nonce" not in st.session_state:
    st.session_state.uploader_nonce = 0

if "selected_llm_model" not in st.session_state:
    st.session_state.selected_llm_model = DEFAULT_LLM_MODEL

if "selected_embedding_model" not in st.session_state:
    st.session_state.selected_embedding_model = DEFAULT_EMBEDDING_MODEL
else:
    _norm_emb = normalize_embedding_model(st.session_state.selected_embedding_model)
    st.session_state.selected_embedding_model = (
        _norm_emb if _norm_emb in AVAILABLE_EMBEDDING_MODELS else DEFAULT_EMBEDDING_MODEL
    )

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

if "messages" not in st.session_state:
    st.session_state.messages = []

if "vectorstore" not in st.session_state:
    st.session_state.vectorstore = None

if "rag_chain" not in st.session_state:
    st.session_state.rag_chain = None

if "indexed_docs_info" not in st.session_state:
    st.session_state.indexed_docs_info = None

if "chain_config" not in st.session_state:
    st.session_state.chain_config = None

if "active_eval_report" not in st.session_state:
    st.session_state.active_eval_report = None

if "active_benchmark_report" not in st.session_state:
    st.session_state.active_benchmark_report = None

if "baseline_hydrated" not in st.session_state:
    st.session_state.baseline_hydrated = False

if "kb_cleared" not in st.session_state:
    st.session_state.kb_cleared = False

if "confirm_reset" not in st.session_state:
    st.session_state.confirm_reset = False

if "active_preset" not in st.session_state:
    st.session_state.active_preset = "baseline"

if "methodology_expanded" not in st.session_state:
    st.session_state.methodology_expanded = False

if "shared_query_preview" not in st.session_state:
    st.session_state.shared_query_preview = ""

if "param_chunk_size_slider" not in st.session_state:
    st.session_state.param_chunk_size_slider = DEFAULT_CHUNK_SIZE
if "param_chunk_size_num" not in st.session_state:
    st.session_state.param_chunk_size_num = DEFAULT_CHUNK_SIZE

if "param_chunk_overlap_slider" not in st.session_state:
    st.session_state.param_chunk_overlap_slider = DEFAULT_CHUNK_OVERLAP
if "param_chunk_overlap_num" not in st.session_state:
    st.session_state.param_chunk_overlap_num = DEFAULT_CHUNK_OVERLAP

if "param_retrieval_k_slider" not in st.session_state:
    st.session_state.param_retrieval_k_slider = DEFAULT_RETRIEVAL_K
if "param_retrieval_k_num" not in st.session_state:
    st.session_state.param_retrieval_k_num = DEFAULT_RETRIEVAL_K

if "param_dense_weight_slider" not in st.session_state:
    st.session_state.param_dense_weight_slider = DEFAULT_DENSE_WEIGHT
if "param_dense_weight_num" not in st.session_state:
    st.session_state.param_dense_weight_num = DEFAULT_DENSE_WEIGHT

if "param_use_hybrid" not in st.session_state:
    st.session_state.param_use_hybrid = True
if "param_use_reranker" not in st.session_state:
    st.session_state.param_use_reranker = True

if "ui_theme" not in st.session_state:
    st.session_state.ui_theme = "light"

if "expand_sources_default" not in st.session_state:
    st.session_state.expand_sources_default = False

if "confirm_delete_account" not in st.session_state:
    st.session_state.confirm_delete_account = False

if "show_sources_panel" not in st.session_state:
    st.session_state.show_sources_panel = True

if "auth_tab_mode" not in st.session_state:
    st.session_state.auth_tab_mode = "Sign In"

if "auth_email_not_found" not in st.session_state:
    st.session_state.auth_email_not_found = ""

if "ingesting_files" not in st.session_state:
    st.session_state.ingesting_files = []

if "query_params_hydrated" not in st.session_state:
    _hydrate_params_from_query()
    st.session_state.query_params_hydrated = True

if not st.session_state.baseline_hydrated and not st.session_state.messages:
    _restore_baseline_state()

if st.session_state.get("ui_theme") == "dark":
    st.markdown(
        """
        <style>
        :root {
            --bg-canvas: #0B0E14;
            --bg-surface: #131722;
            --bg-subtle: #1F2937;
            --text-primary: #F3F4F6;
            --text-secondary: #9CA3AF;
            --border-hairline: #1F2937;
            --accent-primary: #3B82F6;
            --accent-secondary: #14B8A6;
            --accent-tertiary: #818CF8;
            --accent-tertiary-text: #A5B4FC;
            --accent-tertiary-bg: rgba(99, 102, 241, 0.14);
        }
        .stApp, [data-testid="stAppViewContainer"] {
            background-color: #0B0E14 !important;
            color: #F3F4F6 !important;
        }
        [data-testid="stSidebar"] {
            background-color: #131722 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ==============================================================================
# Sidebar: Multi-Chat Navigation, Account & Model Controls (Hidden on Homepage)
# ==============================================================================
user_api_key = get_active_api_key()
selected_llm_model = st.session_state.get("selected_llm_model", DEFAULT_LLM_MODEL)
selected_embedding_model = st.session_state.get("selected_embedding_model", DEFAULT_EMBEDDING_MODEL)
chunk_size = int(st.session_state.param_chunk_size_slider)
chunk_overlap = min(int(st.session_state.param_chunk_overlap_slider), max(50, chunk_size - 50))
retrieval_k = int(st.session_state.param_retrieval_k_slider)
use_hybrid = bool(st.session_state.param_use_hybrid)
use_reranker = bool(st.session_state.param_use_reranker)
dense_weight = float(st.session_state.param_dense_weight_slider)
sparse_weight = round(1.0 - dense_weight, 2)

if st.session_state.active_view == "home":
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"],
        header[data-testid="stHeader"] {
            display: none !important;
        }
        .main .block-container,
        [data-testid="stMainBlockContainer"] {
            padding-top: 0.5rem !important;
            padding-bottom: 42px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
else:
    with st.sidebar:
        st.subheader("Chats & Session")
        _repo = _get_storage_repo()
        _active_user = st.session_state.get("current_user")

        if not _active_user:
            st.caption("Sign in or launch Guest Demo for multi-chat persistence.")
            if st.button("Continue as Guest (Demo)", key="btn_sidebar_guest_demo", type="primary", use_container_width=True):
                try:
                    guest_user = login_guest_demo(_repo)
                    _activate_user_session(guest_user)
                    st.session_state.active_view = "workspace"
                    st.rerun()
                except Exception as exc:
                    render_actionable_error("Guest login failed", exc, key_prefix="sidebar_guest")

            with st.expander("Sign In / Sign Up", expanded=False):
                with st.form("sb_auth_form", clear_on_submit=False, border=False):
                    _sb_email = st.text_input("Email", key="sb_auth_email")
                    _sb_pass = st.text_input("Password", type="password", key="sb_auth_password")
                    _s_in, _s_up = st.columns(2, gap="small")
                    with _s_in:
                        _sb_do_in = st.form_submit_button("Sign In", key="btn_sb_signin", use_container_width=True)
                    with _s_up:
                        _sb_do_up = st.form_submit_button("Sign Up", key="btn_sb_signup", use_container_width=True)
                if _sb_do_in:
                    try:
                        auth_user = authenticate_user(_repo, _sb_email, _sb_pass)
                        _activate_user_session(auth_user, open_draft=True)
                        st.session_state.active_view = "workspace"
                        st.rerun()
                    except Exception as exc:
                        render_actionable_error("Sign in failed", exc, key_prefix="sb_signin")
                if _sb_do_up:
                    try:
                        reg_user = register_user(_repo, _sb_email, _sb_pass)
                        _activate_user_session(reg_user, open_draft=True)
                        st.session_state.active_view = "workspace"
                        st.rerun()
                    except Exception as exc:
                        render_actionable_error("Sign up failed", exc, key_prefix="sb_signup")
        else:
            _role_tag = "Guest Demo" if _active_user.get("role") == "guest" else "User"
            st.caption(f"{_active_user.get('email', '')} ({_role_tag})")
            _chat_col, _out_col = st.columns(2, gap="small")
            with _chat_col:
                if st.button("+ New Chat", key="btn_new_chat", type="primary", use_container_width=True):
                    _enter_draft_chat()
                    st.session_state.active_view = "workspace"
                    st.rerun()
            with _out_col:
                _out_label = "End Guest" if _active_user.get("role") == "guest" else "Sign Out"
                if st.button(_out_label, key="btn_sign_out", use_container_width=True):
                    _handle_sign_out()
                    st.rerun()

            _user_chats = _repo.list_user_chats(_active_user["id"])
            for _chat in _user_chats:
                _is_current = _chat["id"] == st.session_state.get("active_chat_id")
                _btn_label = f"▸ {_chat['title']}" if _is_current else _chat["title"]
                _c_sel, _c_del = st.columns([4.2, 0.8], gap="small")
                with _c_sel:
                    if st.button(
                        _btn_label,
                        key=f"btn_select_chat_{_chat['id']}",
                        use_container_width=True,
                        type="secondary" if _is_current else "tertiary",
                    ):
                        _switch_active_chat(_chat["id"])
                        st.session_state.active_view = "workspace"
                        st.rerun()
                with _c_del:
                    if st.button("×", key=f"btn_delete_chat_{_chat['id']}", help="Delete chat"):
                        _repo.delete_chat(_chat["id"], _active_user["id"])
                        _remaining = _repo.list_user_chats(_active_user["id"])
                        if _is_current or st.session_state.get("active_chat_id") == _chat["id"]:
                            if _remaining:
                                _switch_active_chat(_remaining[0]["id"])
                            else:
                                _enter_draft_chat()
                        st.rerun()

        st.markdown("---")
        _cp_label = "Hide Control Panel" if st.session_state.show_control_panel else "Control Panel"
        if st.button(_cp_label, key="btn_toggle_control_panel", use_container_width=True):
            st.session_state.show_control_panel = not st.session_state.show_control_panel
            st.rerun()

        if st.session_state.show_control_panel:
            st.caption("Document Intelligence & Retrieval Config")

            if not is_api_key_configured():
                st.info("! Pre-computed baseline active. Add GEMINI_API_KEY for live PDF ingestion & Q&A.")
                user_api_key = st.text_input(
                    "Enter Gemini API Key:",
                    type="password",
                    help="Kept in session memory only. Obtain a key at https://aistudio.google.com/.",
                )
            else:
                st.success("✓ Gemini API Key Loaded from .env")

            st.markdown("---")
            st.subheader("Model & Hyperparameters")

            model_options = AVAILABLE_LLM_MODELS
            default_idx = model_options.index(DEFAULT_LLM_MODEL) if DEFAULT_LLM_MODEL in model_options else 0
            selected_llm_model = st.selectbox(
                "LLM Engine",
                options=model_options,
                index=default_idx,
                key="selected_llm_model",
                accept_new_options=False,
                filter_mode=None,
                help="All listed models support Free Tier. Switch models if a daily quota is reached.",
            )
            embed_idx = (
                AVAILABLE_EMBEDDING_MODELS.index(DEFAULT_EMBEDDING_MODEL)
                if DEFAULT_EMBEDDING_MODEL in AVAILABLE_EMBEDDING_MODELS
                else 0
            )
            selected_embedding_model = st.selectbox(
                "Embedding Engine",
                options=AVAILABLE_EMBEDDING_MODELS,
                index=embed_idx,
                key="selected_embedding_model",
                accept_new_options=False,
                filter_mode=None,
                help="Defaults to models/gemini-embedding-001.",
            )

            with st.expander("Token & Retrieval Hyperparameters", expanded=False):
                st.caption("Chunk Size (Chars)")
                cs_s, cs_n = st.columns([3, 1], gap="small")
                with cs_s:
                    st.slider(
                        "Chunk Size (Chars)",
                        min_value=400,
                        max_value=2000,
                        step=100,
                        key="param_chunk_size_slider",
                        on_change=sync_paired_param,
                        args=("param_chunk_size_slider", "param_chunk_size_num"),
                        label_visibility="collapsed",
                        help="Target character length for recursive text splits (~4 chars/token).",
                    )
                with cs_n:
                    st.number_input(
                        "Chunk Size Value",
                        min_value=400,
                        max_value=2000,
                        step=100,
                        key="param_chunk_size_num",
                        on_change=sync_paired_param,
                        args=("param_chunk_size_num", "param_chunk_size_slider"),
                        label_visibility="collapsed",
                    )
                chunk_size = int(st.session_state.param_chunk_size_slider)

                st.caption("Chunk Overlap (Chars)")
                co_s, co_n = st.columns([3, 1], gap="small")
                with co_s:
                    st.slider(
                        "Chunk Overlap (Chars)",
                        min_value=50,
                        max_value=400,
                        step=25,
                        key="param_chunk_overlap_slider",
                        on_change=sync_paired_param,
                        args=("param_chunk_overlap_slider", "param_chunk_overlap_num"),
                        label_visibility="collapsed",
                        help="Character overlap to preserve boundary context (clamped < chunk_size).",
                    )
                with co_n:
                    st.number_input(
                        "Chunk Overlap Value",
                        min_value=50,
                        max_value=400,
                        step=25,
                        key="param_chunk_overlap_num",
                        on_change=sync_paired_param,
                        args=("param_chunk_overlap_num", "param_chunk_overlap_slider"),
                        label_visibility="collapsed",
                    )
                chunk_overlap = min(int(st.session_state.param_chunk_overlap_slider), max(50, chunk_size - 50))

                st.caption("Top-K Retrieval (Final)")
                rk_s, rk_n = st.columns([3, 1], gap="small")
                with rk_s:
                    st.slider(
                        "Top-K Retrieval (Final)",
                        min_value=2,
                        max_value=8,
                        step=1,
                        key="param_retrieval_k_slider",
                        on_change=sync_paired_param,
                        args=("param_retrieval_k_slider", "param_retrieval_k_num"),
                        label_visibility="collapsed",
                        help="Number of grounded chunks passed to the LLM after fusion/reranking.",
                    )
                with rk_n:
                    st.number_input(
                        "Top-K Value",
                        min_value=2,
                        max_value=8,
                        step=1,
                        key="param_retrieval_k_num",
                        on_change=sync_paired_param,
                        args=("param_retrieval_k_num", "param_retrieval_k_slider"),
                        label_visibility="collapsed",
                    )
                retrieval_k = int(st.session_state.param_retrieval_k_slider)

                use_hybrid = st.toggle(
                    "Hybrid Search (BM25 + Dense RRF)",
                    key="param_use_hybrid",
                    help="Combines ChromaDB semantic vectors with sparse BM25 via RRF.",
                )
                use_reranker = st.toggle(
                    "FlashRank Cross-Encoder Reranker",
                    key="param_use_reranker",
                    help="Second-stage local ONNX cross-encoder reranking.",
                )

                st.caption("Dense vs. Sparse Weight (RRF)")
                dw_s, dw_n = st.columns([3, 1], gap="small")
                with dw_s:
                    st.slider(
                        "Dense vs. Sparse Weight (RRF)",
                        min_value=0.1,
                        max_value=0.9,
                        step=0.1,
                        disabled=not use_hybrid,
                        key="param_dense_weight_slider",
                        on_change=sync_paired_param,
                        args=("param_dense_weight_slider", "param_dense_weight_num"),
                        label_visibility="collapsed",
                        help="Weight assigned to dense semantic similarity.",
                    )
                with dw_n:
                    st.number_input(
                        "Dense Weight Value",
                        min_value=0.1,
                        max_value=0.9,
                        step=0.1,
                        disabled=not use_hybrid,
                        key="param_dense_weight_num",
                        on_change=sync_paired_param,
                        args=("param_dense_weight_num", "param_dense_weight_slider"),
                        label_visibility="collapsed",
                    )
                dense_weight = float(st.session_state.param_dense_weight_slider)
                sparse_weight = round(1.0 - dense_weight, 2)

                st.button(
                    "Reset to Default",
                    key="reset_params_default",
                    on_click=reset_parameters_to_default,
                    use_container_width=True,
                )

            st.markdown("---")
            st.subheader("System Specs")
            retrieval_label = "Hybrid (BM25 + RRF)" if use_hybrid else "Dense Vector"
            rerank_label = " + FlashRank" if use_reranker else ""
            active_embed_display = (st.session_state.indexed_docs_info or {}).get(
                "embedding_model", selected_embedding_model
            )
            st.markdown(
                f"""
                - **LLM Engine:** `{selected_llm_model}`
                - **Temperature:** `{DEFAULT_TEMPERATURE:.1f}` (Deterministic)
                - **Embedding Model:** `{active_embed_display}`
                - **Retrieval:** `{retrieval_label}{rerank_label}`
                - **Vector Database:** `{"Supabase pgvector" if is_pgvector_configured() else ("Qdrant" if is_qdrant_configured() else "ChromaDB")}` (Persistent)
                """
            )

            if st.session_state.indexed_docs_info:
                info = st.session_state.indexed_docs_info
                st.markdown(
                    f"""
                    **Active Knowledge Base:**
                    - **Files:** {', '.join(info['files'])}
                    - **Total Pages:** {info['pages']}
                    - **Indexed Chunks:** {info['chunks']}
                    """
                )

            if st.button("Reset Chat & Knowledge Base", use_container_width=True, key="btn_request_reset"):
                st.session_state.confirm_reset = True
                st.rerun()

            if st.session_state.get("confirm_reset", False):
                st.warning("! Confirm clearing local ChromaDB vectorstore and chat history?")
                c_yes, c_no = st.columns(2)
                with c_yes:
                    if st.button("Confirm Reset", type="primary", use_container_width=True, key="btn_confirm_reset"):
                        st.session_state.chat_history = []
                        st.session_state.messages = []
                        st.session_state.vectorstore = None
                        st.session_state.rag_chain = None
                        st.session_state.indexed_docs_info = None
                        st.session_state.kb_cleared = True
                        st.session_state.confirm_reset = False
                        clear_vectorstore(CHROMA_DIR)
                        st.rerun()
                with c_no:
                    if st.button("Cancel", use_container_width=True, key="btn_cancel_reset"):
                        st.session_state.confirm_reset = False
                        st.rerun()

    current_chain_config = (
        selected_llm_model,
        retrieval_k,
        use_hybrid,
        use_reranker,
        dense_weight,
    )
    if user_api_key and st.session_state.chain_config != current_chain_config:
        if st.session_state.vectorstore is not None:
            st.session_state.rag_chain = build_rag_chain(
                vectorstore=st.session_state.vectorstore,
                retrieval_k=retrieval_k,
                model_name=selected_llm_model,
                api_key=user_api_key,
                use_hybrid=use_hybrid,
                use_reranker=use_reranker,
                dense_weight=dense_weight,
                sparse_weight=sparse_weight,
                candidate_k=DEFAULT_HYBRID_CANDIDATES_K,
            )
            st.session_state.chain_config = current_chain_config
        elif _is_cloud_vector_configured() and st.session_state.get("active_doc_ids"):
            st.session_state.rag_chain = None
            st.session_state.chain_config = current_chain_config


# ==============================================================================
# Main Content Area: Homepage Showcase vs. Streamlined NotebookLM Chat Workspace
# ==============================================================================
eval_report = st.session_state.active_eval_report
bench_report = st.session_state.active_benchmark_report

if st.session_state.active_view == "home":
    render_utility_bar()

    _hybrid_metrics = ((eval_report or {}).get("summaries", {}).get("hybrid_reranked", {}).get("metrics", {}))
    _faith_val = float(_hybrid_metrics.get("faithfulness", {}).get("mean", 0.9722) or 0.9722)
    _recall_val = float(_hybrid_metrics.get("context_recall", {}).get("mean", 0.9545) or 0.9545)

    hero_left, hero_right = st.columns([1.08, 1.0], gap="large")
    with hero_left:
        st.markdown(
            """
            <h1 class="home-hero-title">Grounded Document Intelligence,<br/>Verifiably Evaluated.</h1>
            <p class="home-hero-subcopy">
                Deterministic RAG engineered with hybrid retrieval, inline citation grounding,
                and rigorous Ragas evaluation over complex multi-page documents.
            </p>
            """,
            unsafe_allow_html=True,
        )
        st.markdown('<span id="vidya-home-cta-anchor"></span>', unsafe_allow_html=True)
        btn_enter_col, btn_demo_col, _ = st.columns([1.0, 1.35, 0.35], gap="small")
        with btn_enter_col:
            if st.button("Enter Workspace →", key="btn_enter_workspace", type="primary", use_container_width=True):
                enter_workspace()
                st.rerun()
        with btn_demo_col:
            if st.button("Launch PQC Baseline Demo", key="btn_launch_demo", use_container_width=True):
                enter_workspace("baseline")
                st.rerun()

    with hero_right:
        with st.container(border=True, key="sample_card_box"):
            st.markdown(
                """
                <div class="sample-query-header">
                    <span class="sample-query-heading">Sample Grounded Query</span>
                    <span class="live-demo-badge"><span class="live-demo-dot"></span>Live Demo</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(
                "Q: How does FlashRank rerank the dense RRF candidates?",
                key="btn_sample_query",
                use_container_width=True,
            ):
                enter_workspace("sample_query")
                st.rerun()
            st.markdown(
                """
                <div class="sample-answer-box">
                    BM25 and dense ChromaDB embeddings are fused using Reciprocal Rank Fusion (RRF).
                    FlashRank then re-scores the top candidates using a cross-encoder model
                    <span class="sample-cite">[Page 4]</span>, rejecting irrelevant chunks.
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(
                "▾ Source Chunks",
                key="btn_sample_chunks",
                use_container_width=True,
            ):
                enter_workspace("sample_query_chunks")
                st.rerun()
            st.markdown(
                '<div class="sample-chunks-body">Page 4, para 3 · Similarity 0.892</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
    h1, h2, h3 = st.columns(3, gap="medium")
    with h1:
        st.markdown(
            """
            <div class="highlight-card">
                <div class="highlight-label">01 · HYBRID RETRIEVAL</div>
                <div class="highlight-title">BM25 + Dense RRF + FlashRank</div>
                <div class="highlight-body">Fuses sparse lexical matching with ChromaDB semantic vectors via Reciprocal Rank Fusion, then refines candidates with a local cross-encoder reranker.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h2:
        st.markdown(
            """
            <div class="highlight-card">
                <div class="highlight-label">02 · ZERO HALLUCINATION</div>
                <div class="highlight-title">Auditable [Page X] Grounding</div>
                <div class="highlight-body">Deterministic <code>temperature=0.0</code> synthesis enforces inline page citations and an explicit insufficient-context fallback with inspectable source chunks.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h3:
        st.markdown(
            f"""
            <div class="highlight-card">
                <div class="highlight-label">03 · RAGAS V0.5.0</div>
                <div class="highlight-title">{_faith_val:.4f} Faithfulness · {_recall_val:.4f} Recall</div>
                <div class="highlight-body">Benchmarked across 3 retrieval modes on a 20-page PQC specification with CI-gated regression thresholds and FastMCP interoperability.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if eval_report:
        st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
        render_methodology_and_table(eval_report, bench_report)

elif st.session_state.active_view == "auth":
    render_utility_bar()
    if st.button("← Home", key="btn_auth_back_home"):
        return_home()
        st.rerun()

    _, auth_mid, _ = st.columns([1.0, 2.0, 1.0])
    with auth_mid:
        st.markdown("### Sign In to Vidya Workspace")
        st.caption("Sign in or create an account for multi-chat persistence, or continue instantly as Guest.")

        tab_mode = st.radio(
            "Authentication Mode",
            options=["Sign In", "Sign Up"],
            horizontal=True,
            key="auth_tab_mode",
            label_visibility="collapsed",
        )
        if tab_mode == "Sign In":
            with st.form("auth_signin_form", clear_on_submit=False, border=False):
                _a_email = st.text_input("Email", key="auth_signin_email")
                _a_pass = st.text_input("Password", type="password", key="auth_signin_password")
                _do_in = st.form_submit_button("Sign In", key="btn_auth_signin", type="primary", use_container_width=True)
            if _do_in:
                try:
                    auth_user = authenticate_user(_get_storage_repo(), _a_email, _a_pass)
                    st.session_state.auth_email_not_found = ""
                    _activate_user_session(auth_user, open_draft=True)
                    st.session_state.active_view = "workspace"
                    st.rerun()
                except EmailNotFoundError:
                    st.session_state.auth_email_not_found = (_a_email or "").strip().lower()
                except AuthError as exc:
                    st.session_state.auth_email_not_found = ""
                    st.error(str(exc))

            if st.session_state.get("auth_email_not_found"):
                _nf_email = st.session_state.auth_email_not_found
                st.warning(f"Email `{_nf_email}` not found.")

                def _switch_to_signup_instead(prefill_email: str) -> None:
                    st.session_state["auth_signup_email"] = prefill_email
                    st.session_state["auth_tab_mode"] = "Sign Up"
                    st.session_state["auth_email_not_found"] = ""

                st.button(
                    "Sign Up Instead →",
                    key="btn_signup_instead",
                    on_click=_switch_to_signup_instead,
                    args=(_nf_email,),
                    use_container_width=True,
                )
        else:
            with st.form("auth_signup_form", clear_on_submit=False, border=False):
                _r_email = st.text_input("Email", key="auth_signup_email")
                _r_pass = st.text_input("Password", type="password", key="auth_signup_password")
                _do_up = st.form_submit_button("Create Account", key="btn_auth_signup", type="primary", use_container_width=True)
            if _do_up:
                try:
                    reg_user = register_user(_get_storage_repo(), _r_email, _r_pass)
                    st.session_state.auth_email_not_found = ""
                    _activate_user_session(reg_user, open_draft=True)
                    st.session_state.active_view = "workspace"
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))

        st.markdown("---")
        if st.button("Continue as Guest (Demo)", key="btn_guest_demo", use_container_width=True):
            try:
                guest_user = login_guest_demo(_get_storage_repo())
                _activate_user_session(guest_user, create_fresh_chat=True)
                st.session_state.active_view = "workspace"
                st.rerun()
            except Exception as exc:
                render_actionable_error("Guest login failed", exc, key_prefix="auth_guest")

elif st.session_state.active_view == "account":
    render_utility_bar()
    ac_nav1, ac_nav2, _ = st.columns([1.2, 1.0, 2.8], gap="small")
    with ac_nav1:
        if st.button("← Back to Workspace", key="btn_account_back_workspace", use_container_width=True):
            st.session_state.active_view = "workspace"
            st.rerun()
    with ac_nav2:
        if st.button("← Home", key="btn_account_back_home", use_container_width=True):
            return_home()
            st.rerun()

    st.markdown("### Account & App Settings")
    _acc_user = st.session_state.get("current_user")
    _acc_repo = _get_storage_repo()
    if _acc_user:
        _role_label = "Guest Demo" if _acc_user.get("role") == "guest" else "Standard User"
        st.info(f"Signed in as **{_acc_user.get('email', '')}** (`{_role_label}`)")
    else:
        st.info("Not signed in. Sign in or continue as Guest from the Workspace entry.")

    set_col1, set_col2 = st.columns(2, gap="large")
    with set_col1:
        st.subheader("Quality of Life & Appearance")
        _dark_on = st.toggle(
            "Dark Mode",
            value=(st.session_state.get("ui_theme") == "dark"),
            key="toggle_dark_mode",
        )
        _new_theme = "dark" if _dark_on else "light"
        if _new_theme != st.session_state.get("ui_theme"):
            st.session_state.ui_theme = _new_theme
            st.rerun()

        st.checkbox(
            "Expand retrieved source chunks by default",
            key="expand_sources_default",
            help="Automatically expands '[Page X] Inspect Retrieved Context' on assistant answers.",
        )
        st.selectbox(
            "Default LLM Engine",
            options=AVAILABLE_LLM_MODELS,
            key="selected_llm_model",
            accept_new_options=False,
            filter_mode=None,
        )
        st.toggle(
            "Hybrid Search (BM25 + Dense RRF)",
            key="param_use_hybrid",
        )
        st.toggle(
            "FlashRank Cross-Encoder Reranker",
            key="param_use_reranker",
        )

    with set_col2:
        st.subheader("Security & Account Actions")
        if _acc_user and _acc_user.get("role") != "guest":
            _cur_pw = st.text_input("Current Password", type="password", key="acc_cur_pw")
            _new_pw = st.text_input("New Password (min 6 chars)", type="password", key="acc_new_pw")
            _conf_pw = st.text_input("Confirm New Password", type="password", key="acc_conf_pw")
            _do_pw = st.button("Change Password", key="btn_change_pw", use_container_width=True)
            if _do_pw:
                if _new_pw != _conf_pw:
                    st.error("New password and confirmation do not match.")
                else:
                    try:
                        change_user_password(_acc_repo, _acc_user["id"], _cur_pw, _new_pw)
                        st.success("✓ Password updated successfully.")
                    except Exception as exc:
                        render_actionable_error("Password update failed", exc, key_prefix="acc_pw")
        elif _acc_user:
            st.caption("Password changes are disabled for Guest Demo accounts.")

        if _acc_user:
            _so_label = "End Guest Session" if _acc_user.get("role") == "guest" else "Sign Out"
            if st.button(_so_label, key="btn_account_sign_out", use_container_width=True):
                _handle_sign_out()
                st.session_state.active_view = "home"
                st.rerun()

            if _acc_user.get("role") != "guest":
                if st.button("Delete Account", key="btn_request_delete_account", use_container_width=True):
                    st.session_state.confirm_delete_account = True
                    st.rerun()
                if st.session_state.get("confirm_delete_account"):
                    st.warning("! Permanently delete your account, chats, and uploaded PDFs?")
                    _da1, _da2 = st.columns(2, gap="small")
                    with _da1:
                        if st.button("Confirm Delete Account", type="primary", key="btn_confirm_delete_account", use_container_width=True):
                            delete_user_account(
                                _acc_repo,
                                _acc_user["id"],
                                vector_delete_fn=(lambda ids: _delete_cloud_doc_chunks(_acc_user["id"], ids)) if _is_cloud_vector_configured() else None,
                            )
                            _handle_sign_out()
                            st.session_state.confirm_delete_account = False
                            st.session_state.active_view = "home"
                            st.rerun()
                    with _da2:
                        if st.button("Cancel", key="btn_cancel_delete_account", use_container_width=True):
                            st.session_state.confirm_delete_account = False
                            st.rerun()

    if _acc_user:
        st.markdown("---")
        st.subheader("Manage Uploaded PDFs")
        _acc_docs = _acc_repo.list_user_documents(_acc_user["id"])
        if not _acc_docs:
            st.caption("No uploaded PDFs in your library.")
        else:
            for _doc in _acc_docs:
                _doc_id = _doc["id"]
                _d1, _d2 = st.columns([3.8, 1.0], gap="small")
                with _d1:
                    _seed_tag = " (Demo Seed)" if _doc.get("is_demo_seed") else ""
                    st.caption(
                        f"{_doc.get('file_name', 'Document.pdf')}{_seed_tag} · "
                        f"{_doc.get('page_count', 0)}p · {_doc.get('chunk_count', 0)} chunks"
                    )
                with _d2:
                    if not _doc.get("is_demo_seed"):
                        if st.button("Remove", key=f"btn_remove_pdf_{_doc_id}", use_container_width=True):
                            _remove_user_document_permanently(_acc_repo, _acc_user["id"], _doc_id)
                            st.rerun()

else:
    # NotebookLM 3-Pane Workspace: Persistent Sticky Topbar + Center Chat + Right Sources Panel
    _ws_user = st.session_state.get("current_user")
    _ws_chat_id = st.session_state.get("active_chat_id")

    with st.container():
        st.markdown('<span id="vidya-topbar-anchor"></span>', unsafe_allow_html=True)
        nav_col, status_col, metrics_col, acc_col = st.columns(
            [0.9, 2.8, 1.15, 0.95], gap="small"
        )
        with nav_col:
            if st.button("← Home", key="btn_back_home", use_container_width=True):
                return_home()
                st.rerun()
        with status_col:
            if st.session_state.indexed_docs_info:
                info = st.session_state.indexed_docs_info
                kb_label = f"Active KB: {', '.join(info['files'])} · {info['chunks']} chunks"
            elif st.session_state.kb_cleared:
                kb_label = "Knowledge Base Cleared"
            elif st.session_state.messages and st.session_state.get("active_preset"):
                kb_label = "Baseline Demo · Partially_Hybrid_PQC_Auth.pdf (n=12)"
            elif _ws_user and not _ws_chat_id:
                kb_label = "New Chat Window · Send a message or add PDFs to begin"
            else:
                kb_label = "Blank Workspace · No PDFs in this chat"
            st.markdown(
                f'<div class="source-status-pill">{html.escape(kb_label)}</div>',
                unsafe_allow_html=True,
            )
        with metrics_col:
            with st.popover("Eval Metrics", use_container_width=True):
                if eval_report:
                    render_kpi_strip(eval_report)
                    st.markdown("---")
                st.caption("Evaluation Presets")
                pr_a, pr_b = st.columns(2, gap="small")
                with pr_a:
                    if st.button("Preset A: Hybrid PQC Overview", key="btn_preset_a", use_container_width=True):
                        apply_preset("preset_a")
                        st.rerun()
                    if st.button("Preset C: Retrieval Mode Comparison", key="btn_preset_c", use_container_width=True):
                        apply_preset("preset_c")
                        st.rerun()
                with pr_b:
                    if st.button("Preset B: Out-of-Scope Guardrail", key="btn_preset_b", use_container_width=True):
                        apply_preset("preset_b")
                        st.rerun()
                    if st.button("Load Baseline Example", key="btn_preset_baseline", use_container_width=True):
                        apply_preset("baseline")
                        st.rerun()
                if eval_report:
                    render_methodology_and_table(eval_report, bench_report)
        with acc_col:
            _acc_btn_label = "Account" if not _ws_user else ("Guest" if _ws_user.get("role") == "guest" else "Account")
            if st.button(_acc_btn_label, key="btn_account_settings", use_container_width=True):
                st.session_state.active_view = "account"
                st.rerun()

    # Empty state after explicit reset
    if st.session_state.kb_cleared and not st.session_state.rag_chain and not st.session_state.messages:
        st.markdown("### Knowledge Base Cleared — Ready for New PDF")
        st.info(
            'Upload a technical PDF in the Sources panel on the right, '
            'or click "Load Baseline Example" to restore the pre-computed PQC benchmark.'
        )
        if st.button("Load Baseline Example", key="empty_load_baseline"):
            _restore_baseline_state()
            st.rerun()

    # Background PDF upload progress strip (persists across chat switches; terminal results auto-dismiss via push toasts)
    if _ws_user:
        _bg_manager = _get_bg_upload_manager()
        _bg_repo = _get_storage_repo()

        def _emit_bg_upload_toast(job: dict) -> None:
            """Emit an auto-dismissing push notification toast for a terminal background upload."""
            status = job.get("status")
            files = ", ".join(job.get("file_names") or []) or "Document.pdf"
            chat_title = job.get("target_chat_title") or "Chat"

            if status == "completed":
                st.toast(
                    f"✓ Background upload finished: {files} → {chat_title} "
                    f"({job.get('total_chunks', 0)} chunks, {job.get('total_pages', 0)}p)",
                    icon=":material/check_circle:",
                    duration="short",
                )
            elif status == "cancelled":
                st.toast(
                    f"! Cancelled background upload: {files} → {chat_title}",
                    icon=":material/info:",
                    duration="short",
                )
            elif status == "failed":
                raw_err = redact_credentials(str(job.get("error") or "Unknown error")).strip()
                if len(raw_err) > 260:
                    raw_err = f"{raw_err[:257]}..."
                st.toast(
                    f"× Background upload failed ({files} → {chat_title}): {raw_err}",
                    icon=":material/error:",
                    duration="long",
                )

        def _render_bg_status_body(in_fragment: bool = False) -> None:
            def _rerun_app() -> None:
                if in_fragment:
                    st.rerun(scope="app")
                else:
                    st.rerun()

            _jobs = _bg_manager.list_user_jobs(_ws_user["id"])
            if not _jobs:
                return
            _needs_app_rerun = False
            _terminal_jobs: list[dict] = []

            for _job in _jobs:
                _j_id = _job["job_id"]
                _j_status = _job["status"]
                _j_files = ", ".join(_job["file_names"])
                _j_chat = _job.get("target_chat_title") or "Chat"
                if _j_status == "running":
                    _jc1, _jc2 = st.columns([4.4, 0.9], gap="small")
                    with _jc1:
                        st.progress(
                            max(0.02, min(1.0, float(_job.get("progress", 0.0)))),
                            text=f"⟳ Background upload ({_j_files} → {_j_chat}): {_job.get('stage', 'Working...')}",
                        )
                    with _jc2:
                        if st.button("Cancel", key=f"btn_cancel_bg_{_j_id}", use_container_width=True):
                            _bg_manager.cancel_job(_j_id, _ws_user["id"])
                            _rerun_app()
                elif _j_status in ("completed", "cancelled", "failed"):
                    _is_active_chat_completed = (
                        _j_status == "completed"
                        and _job.get("target_chat_id") == st.session_state.get("active_chat_id")
                    )
                    if not _job.get("synced_in_ui"):
                        if _j_status == "completed" and _ws_user.get("role") == "guest":
                            _temp_list = st.session_state.setdefault("guest_temp_doc_ids", [])
                            for _cid in _job.get("created_doc_ids") or []:
                                if _cid not in _temp_list:
                                    _temp_list.append(_cid)
                        if _is_active_chat_completed:
                            _attached_now = _bg_repo.list_chat_documents(_ws_chat_id, _ws_user["id"])
                            st.session_state.active_doc_ids = [d["id"] for d in _attached_now]
                            st.session_state.rag_chain = None
                            st.session_state.kb_cleared = False
                            if _attached_now:
                                st.session_state.indexed_docs_info = {
                                    "files": [d.get("file_name", "Document.pdf") for d in _attached_now],
                                    "pages": sum(int(d.get("page_count") or 0) for d in _attached_now),
                                    "chunks": sum(int(d.get("chunk_count") or 0) for d in _attached_now),
                                    "embedding_model": _attached_now[0].get("embedding_model") or selected_embedding_model,
                                }
                        if in_fragment or _is_active_chat_completed:
                            _bg_manager.mark_job_synced(_j_id)
                            _needs_app_rerun = True
                            continue
                    _terminal_jobs.append(_job)

            if _needs_app_rerun:
                _rerun_app()
                return

            for _job in _terminal_jobs:
                _emit_bg_upload_toast(_job)
                _bg_manager.dismiss_job(_job["job_id"], _ws_user["id"])

        if _bg_manager.has_running_jobs(_ws_user["id"]) and hasattr(st, "fragment"):
            @st.fragment(run_every=2)
            def _bg_live_fragment() -> None:
                _render_bg_status_body(in_fragment=True)

            _bg_live_fragment()
        else:
            _render_bg_status_body(in_fragment=False)

    if st.session_state.show_sources_panel:
        chat_col, sources_col = st.columns([3.2, 1.3], gap="medium")
    else:
        _, _closed_src_col = st.columns([4.1, 0.9], gap="small")
        with _closed_src_col:
            if st.button("Sources ▸", key="btn_toggle_sources", use_container_width=True):
                st.session_state.show_sources_panel = True
                st.rerun()
        chat_col = st.container()
        sources_col = None

    if sources_col is not None:
        with sources_col:
            if st.button("Sources ▾", key="btn_toggle_sources", use_container_width=True):
                st.session_state.show_sources_panel = False
                st.rerun()
            _src_user = _ws_user
            _src_chat_id = _ws_chat_id
            _src_repo = _get_storage_repo()
            _attached_docs = (
                _src_repo.list_chat_documents(_src_chat_id, _src_user["id"])
                if (_src_user and _src_chat_id)
                else []
            )
            if _src_user and _src_user.get("role") == "guest":
                _temp_used = len(st.session_state.get("guest_temp_doc_ids") or [])
                st.caption(
                    f"Guest Quota: {_temp_used}/{GUEST_MAX_TEMP_DOCS} temp PDF (max {GUEST_MAX_PDF_SIZE_MB} MB) · "
                    f"Chat: {len(_attached_docs)}/{MAX_DOCS_PER_CHAT}"
                )
            elif _src_user:
                _user_doc_count = len(_src_repo.list_user_documents(_src_user["id"]))
                st.caption(
                    f"Chat: {len(_attached_docs)}/{MAX_DOCS_PER_CHAT} · "
                    f"Library: {_user_doc_count}/{MAX_DOCS_PER_USER} (max {MAX_PDF_SIZE_MB} MB)"
                )
            else:
                st.caption(f"Local Session (max {MAX_PDF_SIZE_MB} MB per PDF)")

            _ingesting_now = set(st.session_state.get("ingesting_files") or [])
            if _src_user:
                for _bgj in _get_bg_upload_manager().list_user_jobs(_src_user["id"]):
                    if _bgj["status"] == "running" and _bgj.get("target_chat_id") == _src_chat_id:
                        _ingesting_now.update(_bgj.get("file_names") or [])
            if _attached_docs:
                for _adoc in _attached_docs:
                    _aname = _adoc.get("file_name", "Document.pdf")
                    _icon = "⟳" if _aname in _ingesting_now else "✓"
                    _sc1, _sc2 = st.columns([4.0, 0.8], gap="small")
                    with _sc1:
                        st.markdown(
                            f"<div style='font-size:13px;padding:4px 0;'>{html.escape(_icon)} <strong>{html.escape(_aname)}</strong> · {_adoc.get('page_count', 0)}p</div>",
                            unsafe_allow_html=True,
                        )
                    with _sc2:
                        if st.button("×", key=f"btn_detach_source_{_adoc['id']}", help="Remove from this chat"):
                            _src_repo.detach_document_from_chat(_src_chat_id, _adoc["id"], _src_user["id"])
                            _switch_active_chat(_src_chat_id)
                            st.rerun()

            _attached_names = {d.get("file_name", "") for d in _attached_docs}
            for _pending_name in sorted(_ingesting_now - _attached_names):
                st.markdown(
                    f"<div style='font-size:13px;padding:4px 0;color:#4B5563;'>⟳ <strong>{html.escape(_pending_name)}</strong> · indexing in background...</div>",
                    unsafe_allow_html=True,
                )
            _uploader_key = f"inchat_pdf_uploader_{_src_chat_id or 'anon'}_{st.session_state.get('uploader_nonce', 0)}"
            uploaded_files = st.file_uploader(
                f"Add PDF(s) (max {MAX_PDF_SIZE_MB} MB)",
                type=["pdf"],
                accept_multiple_files=True,
                key=_uploader_key,
                help="Select PDF(s) to immediately move into Sources and index in the background.",
            )
            _upload_sig = (
                (_src_chat_id, tuple((f.name, getattr(f, "size", 0)) for f in uploaded_files))
                if uploaded_files
                else None
            )
            if uploaded_files and _upload_sig != st.session_state.get("ingested_upload_sig") and not st.session_state.is_ingesting:
                if not user_api_key:
                    render_actionable_error(
                        "Document ingestion failed",
                        ValueError("Missing GEMINI_API_KEY for embedding generation"),
                        key_prefix="ingest_key",
                    )
                elif _src_user and _is_cloud_vector_configured():
                    try:
                        _file_payloads: list[tuple[str, bytes]] = []
                        for _uf in uploaded_files:
                            if hasattr(_uf, "seek"):
                                _uf.seek(0)
                            _raw_bytes = _uf.read()
                            if not _raw_bytes:
                                raise ValueError(f"Uploaded file '{_uf.name}' is empty.")
                            _file_payloads.append((_uf.name, _raw_bytes))

                        if not _src_chat_id:
                            _existing_c = _src_repo.list_user_chats(_src_user["id"])
                            _draft_title = f"Chat {len(_existing_c) + 1}" if _existing_c else "New Chat"
                            _created_c = _src_repo.create_chat(_src_user["id"], _draft_title)
                            _src_chat_id = _created_c["id"]
                            st.session_state.active_chat_id = _src_chat_id
                            _ws_chat_id = _src_chat_id

                        _bg_emb = _cached_embeddings(user_api_key, selected_embedding_model)
                        _use_pg = is_pgvector_configured()
                        _pg_client = _cached_supabase_client() if _use_pg else None
                        _q_client = _cached_qdrant_client() if (not _use_pg and is_qdrant_configured()) else None
                        _user_chats_now = _src_repo.list_user_chats(_src_user["id"])
                        _target_title = next(
                            (c.get("title", "Chat") for c in _user_chats_now if c["id"] == _src_chat_id),
                            "Chat",
                        )

                        def _bg_upsert(
                            _chunks,
                            _uid: str,
                            _did: str,
                            _fname: str,
                            _cancel_cb,
                            _prog_cb,
                        ) -> int:
                            if _use_pg:
                                if _pg_client is None:
                                    raise ValueError("Supabase client unavailable for pgvector upsert.")
                                return upsert_document_chunks_pgvector(
                                    _pg_client,
                                    _chunks,
                                    _bg_emb,
                                    user_id=_uid,
                                    document_id=_did,
                                    file_name=_fname,
                                    cancel_check=_cancel_cb,
                                    progress_callback=_prog_cb,
                                )
                            return upsert_document_chunks_qdrant(
                                _q_client,
                                _chunks,
                                _bg_emb,
                                user_id=_uid,
                                document_id=_did,
                                file_name=_fname,
                                cancel_check=_cancel_cb,
                                progress_callback=_prog_cb,
                            )

                        def _bg_delete(_uid: str, _did: str) -> None:
                            if _use_pg and _pg_client is not None:
                                delete_document_chunks_pgvector(_pg_client, _uid, _did)
                            elif _q_client is not None:
                                delete_document_chunks_qdrant(_q_client, _uid, _did)

                        _get_bg_upload_manager().submit_upload_job(
                            user_id=_src_user["id"],
                            user_role=_src_user.get("role", "user"),
                            target_chat_id=_src_chat_id,
                            target_chat_title=_target_title,
                            file_payloads=_file_payloads,
                            chunk_size=chunk_size,
                            chunk_overlap=chunk_overlap,
                            llm_model=selected_llm_model,
                            embedding_model=selected_embedding_model,
                            api_key=user_api_key,
                            repo=_src_repo,
                            upsert_fn=_bg_upsert,
                            delete_fn=_bg_delete,
                        )
                        st.session_state.ingested_upload_sig = None
                        st.session_state.uploader_nonce = int(st.session_state.get("uploader_nonce", 0)) + 1
                        st.session_state.kb_cleared = False
                        st.rerun()
                    except Exception as _bg_exc:
                        st.session_state.ingested_upload_sig = None
                        render_actionable_error("Document ingestion failed", _bg_exc, key_prefix="bg_ingest")
                else:
                    if _src_user and not _src_chat_id:
                        _existing_c = _src_repo.list_user_chats(_src_user["id"])
                        _draft_title = f"Chat {len(_existing_c) + 1}" if _existing_c else "New Chat"
                        _created_c = _src_repo.create_chat(_src_user["id"], _draft_title)
                        _src_chat_id = _created_c["id"]
                        st.session_state.active_chat_id = _src_chat_id
                        _ws_chat_id = _src_chat_id
                    st.session_state.is_ingesting = True
                    st.session_state.ingesting_files = [f.name for f in uploaded_files]
                    prev_vectorstore = st.session_state.vectorstore
                    prev_info = st.session_state.indexed_docs_info
                    created_doc_ids: list[str] = []
                    attached_doc_ids: list[str] = []
                    try:
                        with st.spinner(f"Indexing {len(uploaded_files)} PDF(s)..."):
                            all_docs = []
                            total_pages = 0
                            uploaded_records = []

                            for uploaded_file in uploaded_files:
                                if hasattr(uploaded_file, "seek"):
                                    uploaded_file.seek(0)
                                pdf_bytes = uploaded_file.read()
                                if not pdf_bytes:
                                    raise ValueError(f"Uploaded file '{uploaded_file.name}' is empty.")

                                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                                    tmp_file.write(pdf_bytes)
                                    tmp_path = tmp_file.name

                                try:
                                    clean_name = sanitize_text(uploaded_file.name)
                                    docs = load_pdf(tmp_path)
                                    for doc in docs:
                                        doc.metadata["source"] = clean_name
                                        doc.metadata["file_name"] = clean_name

                                    file_chunks = chunk_documents(
                                        documents=docs,
                                        chunk_size=chunk_size,
                                        chunk_overlap=chunk_overlap,
                                    )
                                    if not file_chunks:
                                        raise ValueError(
                                            f"PDF '{clean_name}' contains no extractable text."
                                        )
                                    _, summary_doc = generate_broad_summary_file(
                                        chunks=file_chunks,
                                        file_name=clean_name,
                                        file_hash=compute_sha256(pdf_bytes),
                                        model_name=selected_llm_model,
                                        api_key=user_api_key,
                                    )
                                    uploaded_records.append(
                                        {
                                            "file_name": clean_name,
                                            "pdf_bytes": pdf_bytes,
                                            "page_count": len(docs),
                                            "chunks": [summary_doc] + file_chunks,
                                        }
                                    )
                                    all_docs.extend(docs)
                                    total_pages += len(docs)
                                finally:
                                    try:
                                        os.remove(tmp_path)
                                    except OSError:
                                        pass

                            chunks = [c for rec in uploaded_records for c in rec["chunks"]]

                            if _src_user and _src_chat_id:
                                for rec in uploaded_records:
                                    doc_row = _src_repo.upload_pdf_document(
                                        user_id=_src_user["id"],
                                        file_name=rec["file_name"],
                                        pdf_bytes=rec["pdf_bytes"],
                                        role=_src_user.get("role", "user"),
                                        page_count=rec["page_count"],
                                        chunk_count=len(rec["chunks"]),
                                        embedding_model=selected_embedding_model,
                                    )
                                    if not doc_row.get("deduplicated"):
                                        created_doc_ids.append(doc_row["id"])
                                    if _is_cloud_vector_configured() and not doc_row.get("deduplicated"):
                                        q_emb = _cached_embeddings(user_api_key, selected_embedding_model)
                                        _upsert_cloud_doc_chunks(
                                            rec["chunks"],
                                            q_emb,
                                            user_id=_src_user["id"],
                                            document_id=doc_row["id"],
                                            file_name=rec["file_name"],
                                        )
                                    _src_repo.attach_document_to_chat(
                                        _src_chat_id,
                                        doc_row["id"],
                                        _src_user["id"],
                                    )
                                    attached_doc_ids.append(doc_row["id"])
                                    if _src_user.get("role") == "guest" and not doc_row.get("is_demo_seed"):
                                        temp_list = st.session_state.setdefault("guest_temp_doc_ids", [])
                                        if doc_row["id"] not in temp_list:
                                            temp_list.append(doc_row["id"])

                            if _src_user and _src_chat_id and _is_cloud_vector_configured():
                                attached_now = _src_repo.list_chat_documents(_src_chat_id, _src_user["id"])
                                st.session_state.active_doc_ids = [d["id"] for d in attached_now]
                                st.session_state.rag_chain = _build_cloud_rag_chain(
                                    user_id=_src_user["id"],
                                    document_ids=st.session_state.active_doc_ids,
                                    api_key=user_api_key,
                                    embedding_model=selected_embedding_model,
                                    retrieval_k=retrieval_k,
                                    model_name=selected_llm_model,
                                    use_hybrid=use_hybrid,
                                    use_reranker=use_reranker,
                                    dense_weight=dense_weight,
                                    sparse_weight=sparse_weight,
                                )
                                st.session_state.indexed_docs_info = {
                                    "files": [d.get("file_name", "Document.pdf") for d in attached_now],
                                    "pages": sum(int(d.get("page_count") or 0) for d in attached_now),
                                    "chunks": sum(int(d.get("chunk_count") or 0) for d in attached_now),
                                    "embedding_model": selected_embedding_model,
                                }
                            else:
                                if _src_user and _src_chat_id:
                                    attached_now = _src_repo.list_chat_documents(_src_chat_id, _src_user["id"])
                                    st.session_state.active_doc_ids = [d["id"] for d in attached_now]
                                has_existing_kb = prev_vectorstore is not None
                                st.session_state.vectorstore = None
                                vectorstore = create_or_update_vectorstore(
                                    chunks=chunks,
                                    persist_directory=CHROMA_DIR,
                                    api_key=user_api_key,
                                    replace_existing=not has_existing_kb,
                                    embedding_model=selected_embedding_model,
                                )
                                actual_embed_model = getattr(
                                    vectorstore._embedding_function, "model", selected_embedding_model
                                )
                                st.session_state.vectorstore = vectorstore
                                st.session_state.rag_chain = build_rag_chain(
                                    vectorstore=vectorstore,
                                    retrieval_k=retrieval_k,
                                    model_name=selected_llm_model,
                                    api_key=user_api_key,
                                    use_hybrid=use_hybrid,
                                    use_reranker=use_reranker,
                                    dense_weight=dense_weight,
                                    sparse_weight=sparse_weight,
                                    candidate_k=DEFAULT_HYBRID_CANDIDATES_K,
                                )
                                new_names = [f.name for f in uploaded_files]
                                merged_files = (
                                    list(dict.fromkeys((prev_info or {}).get("files", []) + new_names))
                                    if has_existing_kb and prev_info
                                    else new_names
                                )
                                merged_pages = ((prev_info or {}).get("pages", 0) + total_pages) if (has_existing_kb and prev_info) else total_pages
                                merged_chunks = ((prev_info or {}).get("chunks", 0) + len(chunks)) if (has_existing_kb and prev_info) else len(chunks)
                                st.session_state.indexed_docs_info = {
                                    "files": merged_files,
                                    "pages": merged_pages,
                                    "chunks": merged_chunks,
                                    "embedding_model": actual_embed_model,
                                }

                            st.session_state.chain_config = (
                                selected_llm_model,
                                retrieval_k,
                                use_hybrid,
                                use_reranker,
                                dense_weight,
                            )
                            st.session_state.ingested_upload_sig = None
                            st.session_state.uploader_nonce = int(st.session_state.get("uploader_nonce", 0)) + 1
                            st.session_state.kb_cleared = False
                        st.session_state.is_ingesting = False
                        st.session_state.ingesting_files = []
                        st.success(f"✓ Indexed {len(chunks)} chunks across {total_pages} pages.")
                        st.rerun()

                    except Exception as e:
                        st.session_state.is_ingesting = False
                        st.session_state.ingesting_files = []
                        st.session_state.ingested_upload_sig = None
                        st.session_state.vectorstore = prev_vectorstore
                        if _src_user and _src_chat_id:
                            for _att_id in attached_doc_ids:
                                try:
                                    _src_repo.detach_document_from_chat(_src_chat_id, _att_id, _src_user["id"])
                                except Exception:
                                    pass
                            for _cre_id in created_doc_ids:
                                try:
                                    _src_repo.delete_user_document(_src_user["id"], _cre_id)
                                except Exception:
                                    pass
                                if _is_cloud_vector_configured():
                                    try:
                                        _delete_cloud_doc_chunks(_src_user["id"], [_cre_id])
                                    except Exception:
                                        pass
                                if _cre_id in (st.session_state.get("guest_temp_doc_ids") or []):
                                    st.session_state["guest_temp_doc_ids"].remove(_cre_id)
                            _actual_docs = _src_repo.list_chat_documents(_src_chat_id, _src_user["id"])
                            st.session_state.active_doc_ids = [d["id"] for d in _actual_docs]
                            if _actual_docs:
                                st.session_state.indexed_docs_info = {
                                    "files": [d.get("file_name", "Document.pdf") for d in _actual_docs],
                                    "pages": sum(int(d.get("page_count") or 0) for d in _actual_docs),
                                    "chunks": sum(int(d.get("chunk_count") or 0) for d in _actual_docs),
                                    "embedding_model": _actual_docs[0].get("embedding_model") or selected_embedding_model,
                                }
                            else:
                                st.session_state.indexed_docs_info = None
                        st.error(f"Document ingestion failed: {redact_credentials(str(e))}")

            if _src_user:
                _lib_docs = _src_repo.list_user_documents(_src_user["id"])
                with st.expander(f"Library ({len(_lib_docs)}/{MAX_DOCS_PER_USER})", expanded=False):
                    if not _lib_docs:
                        st.caption("No uploaded PDFs in your library.")
                    else:
                        for _ldoc in _lib_docs:
                            _ldid = _ldoc["id"]
                            _l1, _l2 = st.columns([3.8, 1.1], gap="small")
                            with _l1:
                                _ltag = " (Demo)" if _ldoc.get("is_demo_seed") else ""
                                st.caption(
                                    f"{_ldoc.get('file_name', 'Document.pdf')}{_ltag} · "
                                    f"{_ldoc.get('page_count', 0)}p"
                                )
                            with _l2:
                                if not _ldoc.get("is_demo_seed"):
                                    if st.button(
                                        "Remove",
                                        key=f"btn_lib_remove_doc_{_ldid}",
                                        help="Delete permanently from Library",
                                        use_container_width=True,
                                    ):
                                        _remove_user_document_permanently(_src_repo, _src_user["id"], _ldid)
                                        st.rerun()

    with chat_col:
        # Render Grounded Q&A & Citation Canvas inside a dedicated container above chat_input
        chat_container = st.container()
        with chat_container:
            for msg in st.session_state.messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])
                    if msg["role"] == "assistant" and msg.get("context"):
                        render_source_chunks(msg["context"])

    # Chat Input & Live Response Generation
    user_prompt = st.chat_input("Ask a question about your uploaded document(s)...")

    if user_prompt:
        _qa_user = st.session_state.get("current_user")
        _qa_chat_id = st.session_state.get("active_chat_id")
        _qa_doc_ids = list(st.session_state.get("active_doc_ids") or [])

        if _qa_user and not _qa_chat_id:
            _qa_init_repo = _get_storage_repo()
            _init_title = generate_chat_title(
                user_prompt,
                model_name=selected_llm_model,
                api_key=user_api_key,
            )
            _created_qa_chat = _qa_init_repo.create_chat(_qa_user["id"], _init_title)
            _qa_chat_id = _created_qa_chat["id"]
            st.session_state.active_chat_id = _qa_chat_id
        elif _qa_user and _qa_chat_id:
            _title_repo = _get_storage_repo()
            _cur_chats = _title_repo.list_user_chats(_qa_user["id"])
            _active_chat_row = next((c for c in _cur_chats if c["id"] == _qa_chat_id), None)
            _cur_title = (_active_chat_row or {}).get("title", "")
            if _cur_title == "New Chat" or _cur_title.startswith("Chat "):
                _auto_title = generate_chat_title(
                    user_prompt,
                    model_name=selected_llm_model,
                    api_key=user_api_key,
                )
                _title_repo.rename_chat(_qa_chat_id, _qa_user["id"], _auto_title)

        if _qa_user and _qa_chat_id and not _qa_doc_ids:
            _qa_repo = _get_storage_repo()
            with chat_container:
                st.chat_message("user").markdown(user_prompt)
                fallback_answer = "I cannot find this information in the uploaded document(s)."
                with st.chat_message("assistant"):
                    st.markdown(fallback_answer)
            st.session_state.messages.append({"role": "user", "content": user_prompt})
            _qa_repo.save_message(_qa_chat_id, _qa_user["id"], "user", user_prompt)
            st.session_state.messages.append(
                {"role": "assistant", "content": fallback_answer, "context": []}
            )
            _qa_repo.save_message(
                _qa_chat_id,
                _qa_user["id"],
                "assistant",
                fallback_answer,
                citations_json=[],
            )
            st.session_state.chat_history.append(HumanMessage(content=user_prompt))
            st.session_state.chat_history.append(AIMessage(content=fallback_answer))
            st.rerun()
        elif not st.session_state.rag_chain and not (
            _qa_user and _qa_chat_id and _qa_doc_ids and _is_cloud_vector_configured() and user_api_key
        ):
            st.warning("! Upload and index a PDF in the Sources panel on the right for live queries.")
        else:
            with chat_container:
                st.chat_message("user").markdown(user_prompt)
            st.session_state.messages.append({"role": "user", "content": user_prompt})
            if _qa_user and _qa_chat_id:
                _get_storage_repo().save_message(_qa_chat_id, _qa_user["id"], "user", user_prompt)

            with chat_container:
                with st.chat_message("assistant"):
                    skeleton_slot = st.empty()
                    with skeleton_slot.container():
                        render_skeleton_placeholder("qa")
                    try:
                        if (
                            not st.session_state.rag_chain
                            and _qa_user
                            and _qa_chat_id
                            and _qa_doc_ids
                            and _is_cloud_vector_configured()
                            and user_api_key
                        ):
                            st.session_state.rag_chain = _build_cloud_rag_chain(
                                user_id=_qa_user["id"],
                                document_ids=_qa_doc_ids,
                                api_key=user_api_key,
                                embedding_model=selected_embedding_model,
                                retrieval_k=retrieval_k,
                                model_name=selected_llm_model,
                                use_hybrid=use_hybrid,
                                use_reranker=use_reranker,
                                dense_weight=dense_weight,
                                sparse_weight=sparse_weight,
                            )
                        payload = {
                            "input": user_prompt,
                            "chat_history": st.session_state.chat_history,
                        }
                        try:
                            response = st.session_state.rag_chain.invoke(payload)
                        except Exception as primary_exc:
                            err_msg = str(primary_exc)
                            is_llm_quota = (
                                any(tok in err_msg for tok in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE"))
                                and "embedding" not in err_msg.lower()
                                and (
                                    st.session_state.vectorstore is not None
                                    or (_qa_user and _qa_chat_id and _qa_doc_ids and _is_cloud_vector_configured())
                                )
                            )
                            if not is_llm_quota:
                                raise

                            response = None
                            last_exc = primary_exc
                            for candidate in AVAILABLE_LLM_MODELS:
                                if candidate == selected_llm_model:
                                    continue
                                try:
                                    if _qa_user and _qa_chat_id and _qa_doc_ids and _is_cloud_vector_configured():
                                        fallback_chain = _build_cloud_rag_chain(
                                            user_id=_qa_user["id"],
                                            document_ids=_qa_doc_ids,
                                            api_key=user_api_key,
                                            embedding_model=selected_embedding_model,
                                            retrieval_k=retrieval_k,
                                            model_name=candidate,
                                            use_hybrid=use_hybrid,
                                            use_reranker=use_reranker,
                                            dense_weight=dense_weight,
                                            sparse_weight=sparse_weight,
                                        )
                                    else:
                                        fallback_chain = build_rag_chain(
                                            vectorstore=st.session_state.vectorstore,
                                            retrieval_k=retrieval_k,
                                            model_name=candidate,
                                            api_key=user_api_key,
                                            use_hybrid=use_hybrid,
                                            use_reranker=use_reranker,
                                            dense_weight=dense_weight,
                                            sparse_weight=sparse_weight,
                                            candidate_k=DEFAULT_HYBRID_CANDIDATES_K,
                                        )
                                    response = fallback_chain.invoke(payload)
                                    st.session_state.rag_chain = fallback_chain
                                    st.info(
                                        f"! Auto-switched from `{selected_llm_model}` to `{candidate}` "
                                        "due to Free Tier rate/quota limits."
                                    )
                                    break
                                except Exception as fb_exc:
                                    last_exc = fb_exc

                            if response is None:
                                raise last_exc

                        skeleton_slot.empty()
                        answer_text = extract_text_content(response.get("answer", "No response generated.")) or "No response generated."
                        retrieved_docs = response.get("context", [])

                        st.markdown(answer_text)
                        render_source_chunks(retrieved_docs)

                        st.session_state.messages.append(
                            {
                                "role": "assistant",
                                "content": answer_text,
                                "context": retrieved_docs,
                            }
                        )
                        if _qa_user and _qa_chat_id:
                            _get_storage_repo().save_message(
                                _qa_chat_id,
                                _qa_user["id"],
                                "assistant",
                                answer_text,
                                citations_json=_serialize_citations(retrieved_docs),
                            )
                        st.session_state.chat_history.append(HumanMessage(content=user_prompt))
                        st.session_state.chat_history.append(AIMessage(content=answer_text))
                        st.rerun()

                    except Exception as e:
                        skeleton_slot.empty()
                        render_actionable_error("Answer generation failed", e, key_prefix="qa")

# Reproducibility Footer (11px monospace)
git_hash = get_short_git_hash()
st.markdown(
    f"""
    <div class="repro-footer">
        Vidya v{html.escape(VIDYA_VERSION)} | {html.escape(str(selected_llm_model))} | temp={DEFAULT_TEMPERATURE:.1f} | build {html.escape(str(git_hash))}
    </div>
    """,
    unsafe_allow_html=True,
)

# Keyboard Shortcuts (Cmd/Ctrl + Enter & Esc) with cross-origin iframe fallback
components.html(
    """
    <script>
    (function() {
        try {
            const doc = window.parent.document;
            if (doc._vidyaShortcutsBound) return;
            doc._vidyaShortcutsBound = true;
            doc.addEventListener('keydown', function(e) {
                if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
                    const chatInput = doc.querySelector('[data-testid="stChatInputTextArea"]');
                    if (chatInput) {
                        chatInput.focus();
                    } else {
                        const primaryBtn = doc.querySelector('button[kind="primary"]');
                        if (primaryBtn) primaryBtn.click();
                    }
                } else if (e.key === 'Escape') {
                    const cancelBtn = Array.from(doc.querySelectorAll('button')).find(
                        b => b.innerText && b.innerText.trim() === 'Cancel'
                    );
                    if (cancelBtn) cancelBtn.click();
                }
            });
        } catch (err) {
            // Cross-origin iframe fallback: ignore silently
        }
    })();
    </script>
    """,
    height=0,
)
