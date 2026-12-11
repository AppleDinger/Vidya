"""
Vidya: Enterprise Document Intelligence & Conversational RAG Assistant
Streamlit Application Entrypoint (Editorial Precision Design System).
"""

import csv
import html
import io
import json
import os
import re
import secrets
import subprocess
import tempfile
from types import SimpleNamespace

import streamlit as st
import streamlit.components.v1 as components
from langchain_core.messages import AIMessage, HumanMessage

from src.auth import (
    AuthError,
    QuotaExceededError,
    authenticate_user,
    create_access_token,
    decode_access_token,
    login_guest_demo,
    logout_guest_session,
    read_session_token_from_cookies,
    register_user,
)
from src.chain import build_rag_chain
from src.config import (
    AVAILABLE_EMBEDDING_MODELS,
    AVAILABLE_LLM_MODELS,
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
    MAX_DOCS_PER_CHAT,
    get_active_api_key,
    is_api_key_configured,
    is_jwt_configured,
    is_qdrant_configured,
    is_supabase_configured,
)
from src.ingestion import (
    chunk_documents,
    clear_vectorstore,
    create_or_update_vectorstore,
    delete_document_chunks_qdrant,
    get_embeddings,
    get_qdrant_client,
    load_pdf,
    upsert_document_chunks_qdrant,
)
from src.storage import InMemoryStorageRepository, StorageRepository

# ==============================================================================
# Page Configuration & Editorial Precision Styling
# ==============================================================================
st.set_page_config(
    page_title="Vidya | Document Intelligence & RAG",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;600&display=swap');

    :root {
        --bg-canvas: #F9FAFB;
        --bg-surface: #FFFFFF;
        --bg-subtle: #F3F4F6;
        --text-primary: #111827;
        --text-secondary: #4B5563;
        --border-hairline: #E5E7EB;
        --accent-primary: #1D4ED8;
        --accent-secondary: #0D9488;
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

    header[data-testid="stHeader"] {
        background: transparent;
    }

    .main .block-container {
        max-width: 1280px;
        padding-top: 1.5rem;
        padding-bottom: 4rem;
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

    /* Signature 48px Top Utility Bar */
    .utility-bar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        height: 48px;
        padding: 0 16px;
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 6px;
        margin-bottom: 16px;
    }

    .utility-bar-left {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 14px;
    }

    .utility-acronym {
        font-family: 'JetBrains Mono', monospace;
        font-weight: 600;
        font-size: 14px;
        color: var(--text-primary);
        letter-spacing: -0.02em;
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

    /* Homepage Architecture Highlight Cards */
    .highlight-card {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 6px;
        padding: 16px;
        height: 100%;
    }

    .highlight-label {
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: var(--accent-primary);
        margin-bottom: 6px;
    }

    .highlight-title {
        font-size: 16px;
        font-weight: 600;
        color: var(--text-primary);
        margin-bottom: 6px;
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

    /* Reproducibility Footer (11px Monospace) */
    .repro-footer {
        margin-top: 32px;
        padding-top: 12px;
        border-top: 1px solid var(--border-hairline);
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        font-weight: 400;
        line-height: 1.2;
        color: var(--text-secondary);
        font-variant-numeric: tabular-nums;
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
    with st.expander("› Inspect Retrieved Context & Citations", expanded=False):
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


def enter_workspace(preset_id: str | None = None) -> None:
    """Transition from the Homepage showcase to the streamlined Chat Workspace."""
    st.session_state.active_view = "workspace"
    if preset_id is not None:
        apply_preset(preset_id)
    elif st.session_state.get("rag_chain") is None:
        st.session_state.messages = []
        st.session_state.chat_history = []
        st.session_state.active_preset = None
        st.session_state.kb_cleared = False


def return_home() -> None:
    """Return to the Homepage showcase while preserving active session state."""
    st.session_state.active_view = "home"


def render_utility_bar() -> None:
    """Render the signature 48px [VIDYA] utility bar."""
    st.markdown(
        """
        <div class="utility-bar">
            <div class="utility-bar-left">
                <span class="utility-acronym">[VIDYA]</span>
                <span class="rect-badge">v0.6.0</span>
                <span class="utility-title">Grounded Document Intelligence &amp; RAG Evaluation</span>
            </div>
            <div class="utility-bar-right">
                <a href="https://github.com/ramhm/Vidya/blob/main/dev/SRS.md" target="_blank" rel="noopener">[Docs / SRS]</a>
                <a href="https://github.com/ramhm/Vidya" target="_blank" rel="noopener">[GitHub]</a>
                <a href="https://github.com/ramhm" target="_blank" rel="noopener">[Author]</a>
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
        meta = dict(getattr(doc, "metadata", None) or {})
        serialized.append(
            {
                "page_content": str(getattr(doc, "page_content", "")),
                "metadata": {
                    "file_name": str(meta.get("file_name") or meta.get("source") or "Document"),
                    "page": meta.get("page", "?"),
                    "chunk_index": meta.get("chunk_index", "?"),
                    "document_id": str(meta.get("document_id", "")),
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


def _activate_user_session(user: dict, token: str | None = None) -> None:
    """Hydrate session JWT, user profile, and initial chat thread."""
    st.session_state["_session_jwt"] = token or create_access_token(
        user["id"],
        user["email"],
        user.get("role", "user"),
        secret=_get_session_jwt_secret(),
    )
    st.session_state["current_user"] = user
    if "guest_temp_doc_ids" not in st.session_state:
        st.session_state["guest_temp_doc_ids"] = []

    repo = _get_storage_repo()
    chats = repo.list_user_chats(user["id"])
    if not chats:
        created = repo.create_chat(user["id"], "New Chat")
        chats = [created]
    _switch_active_chat(chats[0]["id"])


def _handle_sign_out() -> None:
    """Sign out current user, purging Guest temporary uploads when applicable."""
    user = st.session_state.get("current_user")
    repo = _get_storage_repo()
    if user and user.get("role") == "guest":
        temp_ids = list(st.session_state.get("guest_temp_doc_ids") or [])

        def _delete_qdrant_docs(doc_ids: list[str]) -> None:
            if is_qdrant_configured():
                q_client = get_qdrant_client()
                for doc_id in doc_ids:
                    delete_document_chunks_qdrant(q_client, user["id"], doc_id)

        logout_guest_session(
            repo,
            user["id"],
            temp_ids,
            vector_delete_fn=_delete_qdrant_docs if is_qdrant_configured() else None,
        )

    st.session_state["_session_jwt"] = None
    st.session_state["current_user"] = None
    st.session_state["active_chat_id"] = None
    st.session_state["active_doc_ids"] = []
    st.session_state["guest_temp_doc_ids"] = []
    _restore_baseline_state()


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

if "query_params_hydrated" not in st.session_state:
    _hydrate_params_from_query()
    st.session_state.query_params_hydrated = True

if not st.session_state.baseline_hydrated and not st.session_state.messages:
    _restore_baseline_state()


# ==============================================================================
# Sidebar: Multi-Chat Navigation, Account & Model Controls
# ==============================================================================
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
            _sb_email = st.text_input("Email", key="sb_auth_email")
            _sb_pass = st.text_input("Password", type="password", key="sb_auth_password")
            _s_in, _s_up = st.columns(2, gap="small")
            with _s_in:
                if st.button("Sign In", key="btn_sb_signin", use_container_width=True):
                    try:
                        auth_user = authenticate_user(_repo, _sb_email, _sb_pass)
                        _activate_user_session(auth_user)
                        st.session_state.active_view = "workspace"
                        st.rerun()
                    except Exception as exc:
                        render_actionable_error("Sign in failed", exc, key_prefix="sb_signin")
            with _s_up:
                if st.button("Sign Up", key="btn_sb_signup", use_container_width=True):
                    try:
                        reg_user = register_user(_repo, _sb_email, _sb_pass)
                        _activate_user_session(reg_user)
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
                _existing = _repo.list_user_chats(_active_user["id"])
                _new_chat = _repo.create_chat(_active_user["id"], f"Chat {len(_existing) + 1}")
                _switch_active_chat(_new_chat["id"])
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
            if st.button(
                _btn_label,
                key=f"btn_select_chat_{_chat['id']}",
                use_container_width=True,
                type="secondary" if _is_current else "tertiary",
            ):
                _switch_active_chat(_chat["id"])
                st.session_state.active_view = "workspace"
                st.rerun()

        if st.session_state.get("active_chat_id"):
            _cur_chat = next(
                (c for c in _user_chats if c["id"] == st.session_state.active_chat_id),
                None,
            )
            with st.expander("Manage Active Chat", expanded=False):
                _rename_val = st.text_input(
                    "Chat Title",
                    value=_cur_chat["title"] if _cur_chat else "",
                    key="rename_chat_title",
                )
                _rc1, _rc2 = st.columns(2, gap="small")
                with _rc1:
                    if st.button("Rename", key="btn_rename_chat", use_container_width=True):
                        if _rename_val.strip():
                            _repo.rename_chat(
                                st.session_state.active_chat_id,
                                _active_user["id"],
                                _rename_val.strip(),
                            )
                            st.rerun()
                with _rc2:
                    if st.button("Delete Chat", key="btn_delete_chat", use_container_width=True):
                        _repo.delete_chat(st.session_state.active_chat_id, _active_user["id"])
                        _remaining = _repo.list_user_chats(_active_user["id"])
                        if not _remaining:
                            _fallback = _repo.create_chat(_active_user["id"], "New Chat")
                            _remaining = [_fallback]
                        _switch_active_chat(_remaining[0]["id"])
                        st.rerun()

    st.markdown("---")
    st.subheader("Control Panel")
    st.caption("Document Intelligence & Retrieval Config")

    user_api_key = get_active_api_key()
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

    current_chain_config = (
        selected_llm_model,
        retrieval_k,
        use_hybrid,
        use_reranker,
        dense_weight,
    )
    if (
        st.session_state.vectorstore is not None
        and user_api_key
        and st.session_state.chain_config != current_chain_config
    ):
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
        - **Vector Database:** `ChromaDB` (Persistent)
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


# ==============================================================================
# Main Content Area: Homepage Showcase vs. Streamlined NotebookLM Chat Workspace
# ==============================================================================
eval_report = st.session_state.active_eval_report
bench_report = st.session_state.active_benchmark_report

if st.session_state.active_view == "home":
    render_utility_bar()
    st.markdown(
        """
        <div class="summary-strip">
            <strong>Deterministic Citation-Grounded RAG:</strong> Vidya retrieves technical document chunks via Hybrid BM25 + ChromaDB RRF and FlashRank cross-encoder reranking, synthesizing <code>[Page X]</code>-cited answers at <code>temp=0.0</code> (<code>temperature=0.0</code>) with automated RAGAS verification.
        </div>
        """,
        unsafe_allow_html=True,
    )

    h1, h2, h3 = st.columns(3, gap="medium")
    with h1:
        st.markdown(
            """
            <div class="highlight-card">
                <div class="highlight-label">01 · Hybrid Retrieval</div>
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
                <div class="highlight-label">02 · Zero Hallucination</div>
                <div class="highlight-title">Auditable [Page X] Grounding</div>
                <div class="highlight-body">Deterministic <code>temperature=0.0</code> synthesis enforces inline page citations and an explicit insufficient-context fallback with inspectable source chunks.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h3:
        st.markdown(
            """
            <div class="highlight-card">
                <div class="highlight-label">03 · RAGAS v0.5.0</div>
                <div class="highlight-title">0.9722 Faithfulness · 0.9545 Recall</div>
                <div class="highlight-body">Benchmarked across 3 retrieval modes on a 20-page PQC specification with CI-gated regression thresholds and FastMCP interoperability.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)
    cta_col, demo_col, guest_col, _ = st.columns([1.2, 1.4, 1.5, 0.9], gap="small")
    with cta_col:
        if st.button("Enter Workspace →", key="btn_enter_workspace", type="primary", use_container_width=True):
            enter_workspace()
            st.rerun()
    with demo_col:
        if st.button("Launch PQC Baseline Demo", key="btn_launch_demo", use_container_width=True):
            enter_workspace("baseline")
            st.rerun()
    with guest_col:
        if st.button("Continue as Guest (Demo)", key="btn_guest_demo", use_container_width=True):
            try:
                guest_user = login_guest_demo(_get_storage_repo())
                _activate_user_session(guest_user)
                st.session_state.active_view = "workspace"
                st.rerun()
            except Exception as exc:
                render_actionable_error("Guest login failed", exc, key_prefix="home_guest")

    if not st.session_state.get("current_user"):
        with st.expander("Sign In / Create Account (Multi-Chat Cloud Persistence)", expanded=False):
            _home_email = st.text_input("Email", key="home_auth_email")
            _home_pass = st.text_input("Password", type="password", key="home_auth_password")
            _h_in, _h_up, _ = st.columns([1.0, 1.0, 3.0], gap="small")
            with _h_in:
                if st.button("Sign In", key="btn_home_signin", use_container_width=True):
                    try:
                        auth_user = authenticate_user(_get_storage_repo(), _home_email, _home_pass)
                        _activate_user_session(auth_user)
                        st.session_state.active_view = "workspace"
                        st.rerun()
                    except Exception as exc:
                        render_actionable_error("Sign in failed", exc, key_prefix="home_signin")
            with _h_up:
                if st.button("Sign Up", key="btn_home_signup", use_container_width=True):
                    try:
                        reg_user = register_user(_get_storage_repo(), _home_email, _home_pass)
                        _activate_user_session(reg_user)
                        st.session_state.active_view = "workspace"
                        st.rerun()
                    except Exception as exc:
                        render_actionable_error("Sign up failed", exc, key_prefix="home_signup")

    if eval_report:
        st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)
        render_methodology_and_table(eval_report, bench_report)

else:
    # Streamlined NotebookLM-Style Chat Workspace
    nav_col, status_col, metrics_col = st.columns([1.0, 3.0, 1.4], gap="small")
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
        else:
            kb_label = "Blank Workspace · No PDF Indexed"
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

    st.markdown("<hr style='margin: 8px 0 16px 0; border-color: var(--border-hairline);'>", unsafe_allow_html=True)

    # Empty state after explicit reset
    if st.session_state.kb_cleared and not st.session_state.rag_chain and not st.session_state.messages:
        st.markdown("### Knowledge Base Cleared — Ready for New PDF")
        st.info(
            'Open "+ Sources" below to upload a technical PDF and click "Ingest & Index Document(s)", '
            'or click "Load Baseline Example" to restore the pre-computed PQC benchmark.'
        )
        if st.button("Load Baseline Example", key="empty_load_baseline"):
            _restore_baseline_state()
            st.rerun()

    # Render Grounded Q&A & Citation Canvas
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and msg.get("context"):
                render_source_chunks(msg["context"])

    # In-Chat Source Attachment Bar (NotebookLM-style)
    src_col, hint_col = st.columns([1.2, 3.8], gap="small")
    with src_col:
        with st.popover("+ Sources", use_container_width=True):
            _src_user = st.session_state.get("current_user")
            _src_chat_id = st.session_state.get("active_chat_id")
            if _src_user and _src_chat_id:
                _src_repo = _get_storage_repo()
                _attached_ids = set(st.session_state.get("active_doc_ids") or [])
                _library_docs = _src_repo.list_user_documents(_src_user["id"])
                if _library_docs:
                    st.caption(
                        f"Your PDF Library ({len(_attached_ids)}/{MAX_DOCS_PER_CHAT} attached to this chat)"
                    )
                    for _lib_doc in _library_docs:
                        _doc_id = _lib_doc["id"]
                        _is_attached = _doc_id in _attached_ids
                        _d_col, _b_col = st.columns([3.0, 1.2], gap="small")
                        with _d_col:
                            st.caption(
                                f"{'✓ ' if _is_attached else ''}{_lib_doc.get('file_name', 'Document.pdf')}"
                            )
                        with _b_col:
                            if _is_attached:
                                if st.button("Detach", key=f"btn_detach_doc_{_doc_id}", use_container_width=True):
                                    _src_repo.detach_document_from_chat(_src_chat_id, _doc_id, _src_user["id"])
                                    _switch_active_chat(_src_chat_id)
                                    st.session_state.rag_chain = None
                                    st.rerun()
                            else:
                                if st.button("Attach", key=f"btn_attach_doc_{_doc_id}", use_container_width=True):
                                    try:
                                        _src_repo.attach_document_to_chat(_src_chat_id, _doc_id, _src_user["id"])
                                        _switch_active_chat(_src_chat_id)
                                        st.session_state.rag_chain = None
                                        st.rerun()
                                    except QuotaExceededError as q_exc:
                                        render_actionable_error("Chat source limit reached", q_exc, key_prefix=f"attach_{_doc_id}")
                    st.markdown("---")

            uploaded_files = st.file_uploader(
                "Upload Technical / Research PDF(s)",
                type=["pdf"],
                accept_multiple_files=True,
                key="inchat_pdf_uploader",
                help="Upload multi-page PDFs to add to your active chat knowledge base.",
            )
            if uploaded_files:
                ingest_label = (
                    "Indexing Document(s)..."
                    if st.session_state.is_ingesting
                    else "Ingest & Index Document(s)"
                )
                if st.button(
                    ingest_label,
                    use_container_width=True,
                    type="primary",
                    key="btn_ingest_sources",
                    disabled=st.session_state.is_ingesting,
                ):
                    if not user_api_key:
                        render_actionable_error(
                            "Document ingestion failed",
                            ValueError("Missing GEMINI_API_KEY for embedding generation"),
                            key_prefix="ingest_key",
                        )
                    else:
                        st.session_state.is_ingesting = True
                        skeleton_slot = st.empty()
                        with skeleton_slot.container():
                            render_skeleton_placeholder("qa")
                        try:
                            with st.spinner("Loading, chunking, and embedding PDF(s)..."):
                                all_docs = []
                                total_pages = 0
                                uploaded_records = []

                                for uploaded_file in uploaded_files:
                                    pdf_bytes = uploaded_file.read()
                                    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                                        tmp_file.write(pdf_bytes)
                                        tmp_path = tmp_file.name

                                    docs = load_pdf(tmp_path)
                                    for doc in docs:
                                        doc.metadata["source"] = uploaded_file.name
                                        doc.metadata["file_name"] = uploaded_file.name

                                    file_chunks = chunk_documents(
                                        documents=docs,
                                        chunk_size=chunk_size,
                                        chunk_overlap=chunk_overlap,
                                    )
                                    uploaded_records.append(
                                        {
                                            "file_name": uploaded_file.name,
                                            "pdf_bytes": pdf_bytes,
                                            "page_count": len(docs),
                                            "chunks": file_chunks,
                                        }
                                    )
                                    all_docs.extend(docs)
                                    total_pages += len(docs)
                                    try:
                                        os.remove(tmp_path)
                                    except OSError:
                                        pass

                                chunks = [c for rec in uploaded_records for c in rec["chunks"]]

                                if _src_user and _src_chat_id:
                                    _src_repo = _get_storage_repo()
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
                                        _src_repo.attach_document_to_chat(
                                            _src_chat_id,
                                            doc_row["id"],
                                            _src_user["id"],
                                        )
                                        if _src_user.get("role") == "guest" and not doc_row.get("is_demo_seed"):
                                            temp_list = st.session_state.setdefault("guest_temp_doc_ids", [])
                                            if doc_row["id"] not in temp_list:
                                                temp_list.append(doc_row["id"])
                                        if is_qdrant_configured():
                                            q_client = get_qdrant_client()
                                            q_emb = get_embeddings(api_key=user_api_key, model_name=selected_embedding_model)
                                            upsert_document_chunks_qdrant(
                                                q_client,
                                                rec["chunks"],
                                                q_emb,
                                                user_id=_src_user["id"],
                                                document_id=doc_row["id"],
                                                file_name=rec["file_name"],
                                            )
                                    _switch_active_chat(_src_chat_id)

                                if _src_user and _src_chat_id and is_qdrant_configured():
                                    q_client = get_qdrant_client()
                                    q_emb = get_embeddings(api_key=user_api_key, model_name=selected_embedding_model)
                                    rag_chain = build_rag_chain(
                                        qdrant_client=q_client,
                                        embeddings=q_emb,
                                        user_id=_src_user["id"],
                                        document_ids=st.session_state.get("active_doc_ids") or [],
                                        retrieval_k=retrieval_k,
                                        model_name=selected_llm_model,
                                        api_key=user_api_key,
                                        use_hybrid=use_hybrid,
                                        use_reranker=use_reranker,
                                        dense_weight=dense_weight,
                                        sparse_weight=sparse_weight,
                                        candidate_k=DEFAULT_HYBRID_CANDIDATES_K,
                                    )
                                    st.session_state.rag_chain = rag_chain
                                else:
                                    has_existing_kb = st.session_state.vectorstore is not None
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

                                    rag_chain = build_rag_chain(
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

                                    prev_info = st.session_state.indexed_docs_info if has_existing_kb else None
                                    new_names = [f.name for f in uploaded_files]
                                    merged_files = (
                                        list(dict.fromkeys((prev_info or {}).get("files", []) + new_names))
                                        if prev_info
                                        else new_names
                                    )
                                    merged_pages = ((prev_info or {}).get("pages", 0) + total_pages) if prev_info else total_pages
                                    merged_chunks = ((prev_info or {}).get("chunks", 0) + len(chunks)) if prev_info else len(chunks)

                                    st.session_state.vectorstore = vectorstore
                                    st.session_state.rag_chain = rag_chain
                                    st.session_state.indexed_docs_info = {
                                        "files": merged_files,
                                        "pages": merged_pages,
                                        "chunks": merged_chunks,
                                        "embedding_model": actual_embed_model,
                                    }
                                    if not has_existing_kb and not (_src_user and _src_chat_id):
                                        st.session_state.chat_history = []
                                        st.session_state.messages = []

                                st.session_state.chain_config = (
                                    selected_llm_model,
                                    retrieval_k,
                                    use_hybrid,
                                    use_reranker,
                                    dense_weight,
                                )
                                st.session_state.kb_cleared = False
                            st.session_state.is_ingesting = False
                            skeleton_slot.empty()
                            st.success(f"✓ Indexed {len(chunks)} chunks across {total_pages} pages.")
                            st.rerun()

                        except Exception as e:
                            st.session_state.is_ingesting = False
                            skeleton_slot.empty()
                            render_actionable_error("Document ingestion failed", e, key_prefix="ingest")
    with hint_col:
        if st.session_state.indexed_docs_info:
            st.caption("Live RAG active — ask questions below or open + Sources to add/replace PDFs.")
        else:
            st.caption("Open + Sources to upload PDF(s) for live Q&A, or open the sidebar for LLM/retrieval settings.")

    # Chat Input & Live Response Generation
    user_prompt = st.chat_input("Ask a question about your uploaded document(s)...")

    if user_prompt:
        _qa_user = st.session_state.get("current_user")
        _qa_chat_id = st.session_state.get("active_chat_id")
        _qa_doc_ids = list(st.session_state.get("active_doc_ids") or [])

        if _qa_user and _qa_chat_id and not _qa_doc_ids:
            _qa_repo = _get_storage_repo()
            st.chat_message("user").markdown(user_prompt)
            st.session_state.messages.append({"role": "user", "content": user_prompt})
            _qa_repo.save_message(_qa_chat_id, _qa_user["id"], "user", user_prompt)

            fallback_answer = "I cannot find this information in the uploaded document(s)."
            with st.chat_message("assistant"):
                st.markdown(fallback_answer)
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
        elif (
            _qa_user
            and _qa_chat_id
            and _qa_doc_ids
            and not st.session_state.rag_chain
            and is_qdrant_configured()
            and user_api_key
        ):
            st.session_state.rag_chain = build_rag_chain(
                qdrant_client=get_qdrant_client(),
                embeddings=get_embeddings(api_key=user_api_key, model_name=selected_embedding_model),
                user_id=_qa_user["id"],
                document_ids=_qa_doc_ids,
                retrieval_k=retrieval_k,
                model_name=selected_llm_model,
                api_key=user_api_key,
                use_hybrid=use_hybrid,
                use_reranker=use_reranker,
                dense_weight=dense_weight,
                sparse_weight=sparse_weight,
                candidate_k=DEFAULT_HYBRID_CANDIDATES_K,
            )

        if _qa_user and _qa_chat_id and not _qa_doc_ids:
            pass
        elif not st.session_state.rag_chain:
            st.warning("! Open '+ Sources' above to upload and index a PDF for live queries (pre-computed PQC baseline is shown above).")
        else:
            st.chat_message("user").markdown(user_prompt)
            st.session_state.messages.append({"role": "user", "content": user_prompt})
            if _qa_user and _qa_chat_id:
                _get_storage_repo().save_message(_qa_chat_id, _qa_user["id"], "user", user_prompt)

            with st.chat_message("assistant"):
                skeleton_slot = st.empty()
                with skeleton_slot.container():
                    render_skeleton_placeholder("qa")
                try:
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
                            and st.session_state.vectorstore is not None
                        )
                        if not is_llm_quota:
                            raise

                        response = None
                        last_exc = primary_exc
                        for candidate in AVAILABLE_LLM_MODELS:
                            if candidate == selected_llm_model:
                                continue
                            try:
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
                    answer_text = str(response.get("answer", "No response generated."))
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

                except Exception as e:
                    skeleton_slot.empty()
                    render_actionable_error("Answer generation failed", e, key_prefix="qa")

# Reproducibility Footer (11px monospace)
git_hash = get_short_git_hash()
st.markdown(
    f"""
    <div class="repro-footer">
        Partially_Hybrid_PQC_Auth_qa.jsonl v{html.escape(str(DEFAULT_EVAL_SCHEMA_VERSION))} | {html.escape(str(selected_llm_model))} | temp={DEFAULT_TEMPERATURE:.1f} | build {html.escape(str(git_hash))}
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
