"""
Configuration Module for Vidya RAG System.

Centralizes environment variables, model identifiers, chunking parameters,
and directory paths for reproducible and maintainable execution.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Base project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CHROMA_DIR = DATA_DIR / "chroma_db"
UPLOADS_DIR = DATA_DIR / "uploads"
EVAL_DATASETS_DIR = DATA_DIR / "eval_datasets"
EVAL_RESULTS_DIR = DATA_DIR / "eval_results"
EVAL_CHROMA_DIR = DATA_DIR / "eval_chroma_db"
SUMMARIES_DIR = DATA_DIR / "summaries"

# Ensure data directories exist
DATA_DIR.mkdir(exist_ok=True)
CHROMA_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)
EVAL_DATASETS_DIR.mkdir(exist_ok=True)
EVAL_RESULTS_DIR.mkdir(exist_ok=True)
SUMMARIES_DIR.mkdir(exist_ok=True)

# Load environment variables from .env file
load_dotenv(dotenv_path=BASE_DIR / ".env")


def _get_streamlit_secret(key: str) -> str:
    """Read a secret from st.secrets only when Streamlit runtime is active."""
    st_mod = sys.modules.get("streamlit")
    if st_mod is None:
        return ""
    runtime = getattr(st_mod, "runtime", None)
    exists_fn = getattr(runtime, "exists", None)
    if not callable(exists_fn) or not exists_fn():
        return ""
    try:
        secrets_obj = getattr(st_mod, "secrets", None)
        if secrets_obj is None:
            return ""
        val = secrets_obj[key]
        return "" if val is None else str(val).strip()
    except Exception:
        return ""


def get_config_value(key: str, default: str = "") -> str:
    """Return os.getenv(key) first, falling back to st.secrets only inside Streamlit."""
    env_val = (os.getenv(key) or "").strip()
    if env_val:
        return env_val
    secret_val = _get_streamlit_secret(key)
    if secret_val:
        return secret_val
    return (default or "").strip()


# API Keys & Secrets
# Prioritize GEMINI_API_KEY, with fallback to GOOGLE_API_KEY
GEMINI_API_KEY = get_config_value("GEMINI_API_KEY") or get_config_value("GOOGLE_API_KEY", "")

# Phase 06: Supabase, Qdrant, JWT & Guest/Demo Settings
SUPABASE_URL = get_config_value("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = get_config_value("SUPABASE_SERVICE_ROLE_KEY", "")
SUPABASE_STORAGE_BUCKET = get_config_value("SUPABASE_STORAGE_BUCKET", "vidya-pdfs") or "vidya-pdfs"

QDRANT_URL = get_config_value("QDRANT_URL", "")
QDRANT_API_KEY = get_config_value("QDRANT_API_KEY", "")
QDRANT_COLLECTION_NAME = get_config_value("QDRANT_COLLECTION_NAME", "vidya_chunks") or "vidya_chunks"
VECTOR_BACKEND = get_config_value("VECTOR_BACKEND", "").lower()

JWT_SECRET_KEY = get_config_value("JWT_SECRET_KEY", "")
JWT_ALGORITHM = "HS256"
JWT_TTL_HOURS = int(get_config_value("JWT_TTL_HOURS", "24") or "24")
AUTH_COOKIE_NAME = "vidya_session"
AUTH_COOKIE_SECURE = get_config_value("AUTH_COOKIE_SECURE", "false").lower() in {"1", "true", "yes"}

DEMO_GUEST_EMAIL = get_config_value("DEMO_GUEST_EMAIL", "guest@vidya.demo") or "guest@vidya.demo"
DEMO_SEED_PDF_PATH = BASE_DIR / "assets" / "Partially_Hybrid_PQC_Auth.pdf"

# Byte-exact Upload & Attachment Quotas (Phase 06)
MAX_PDF_SIZE_MB = 20
MAX_PDF_SIZE_BYTES = 20 * 1024 * 1024
MAX_DOCS_PER_USER = 20
MAX_DOCS_PER_CHAT = 5
GUEST_MAX_PDF_SIZE_MB = 5
GUEST_MAX_PDF_SIZE_BYTES = 5 * 1024 * 1024
GUEST_MAX_TEMP_DOCS = 1


# LLM & Embedding Settings
# gemini-2.5-flash offers low-latency reasoning; gemini-2.5-pro offers deep multi-page synthesis
_LEGACY_LLM_ALIASES = {
    "gemini-1.5-pro": "gemini-2.5-flash",
    "gemini-1.5-flash": "gemini-2.5-flash",
    "gemini-2.0-flash": "gemini-2.5-flash",
    "gemini-2.5-pro": "gemini-2.5-flash",
    "gemini-2.5-flash-lite": "gemini-2.5-flash",
}
_LEGACY_EMBEDDING_ALIASES = {
    "models/text-embedding-004": "models/gemini-embedding-001",
    "text-embedding-004": "models/gemini-embedding-001",
    "models/gemini-embedding-004": "models/gemini-embedding-001",
    "gemini-embedding-004": "models/gemini-embedding-001",
    "models/embedding-001": "models/gemini-embedding-001",
    "embedding-001": "models/gemini-embedding-001",
}


def normalize_embedding_model(model_name: str | None) -> str:
    """Resolve deprecated/alias embedding model names to a supported Gemini model."""
    cleaned = (model_name or "").strip() or "models/gemini-embedding-001"
    return _LEGACY_EMBEDDING_ALIASES.get(cleaned, cleaned)


_raw_llm = get_config_value("GEMINI_MODEL_NAME", "gemini-2.5-flash") or "gemini-2.5-flash"
DEFAULT_LLM_MODEL = _LEGACY_LLM_ALIASES.get(_raw_llm, _raw_llm)
AVAILABLE_LLM_MODELS = [
    "gemini-2.5-flash",
    "gemini-3-flash-preview",
    "gemini-flash-latest",
]
# models/gemini-embedding-001 delivers state-of-the-art retrieval performance
_raw_embed = get_config_value("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001") or "models/gemini-embedding-001"
DEFAULT_EMBEDDING_MODEL = normalize_embedding_model(_raw_embed)
AVAILABLE_EMBEDDING_MODELS = [
    "models/gemini-embedding-001",
    "models/gemini-embedding-2",
    "models/gemini-embedding-2-preview",
]
EMBEDDING_DIMENSIONS = {
    "models/gemini-embedding-001": 3072,
    "models/gemini-embedding-2": 3072,
    "models/gemini-embedding-2-preview": 3072,
}
DEFAULT_TEMPERATURE = 0.0

# Chunking & Token Budgeting Strategy
# - chunk_size=1000 characters (~200-250 tokens): Captures full semantic thoughts/paragraphs
# - chunk_overlap=200 characters (~40-50 tokens): Preserves contextual continuity across split boundaries
DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 200

# Retrieval & Hybrid Reranking Parameters (Phase 1 / v0.4.0)
DEFAULT_RETRIEVAL_K = 4
DEFAULT_HYBRID_CANDIDATES_K = 10
DEFAULT_RERANK_TOP_N = 4
DEFAULT_DENSE_WEIGHT = 0.5
DEFAULT_SPARSE_WEIGHT = 0.5
DEFAULT_RERANKER_MODEL = "ms-marco-MiniLM-L-12-v2"

# Synthetic QA Dataset Generation Parameters (Phase 2 / v0.5.0)
DEFAULT_EVAL_NUM_SAMPLES = 12
DEFAULT_EVAL_SEED = 42
DEFAULT_EVAL_MIN_CHUNK_CHARS = 150
DEFAULT_EVAL_REQUEST_DELAY_SECONDS = 6.5
DEFAULT_EVAL_MAX_RETRIES = 3
DEFAULT_EVAL_SCHEMA_VERSION = "1.0"

# Automated RAGAS Scoring Suite Parameters (Phase 3 / v0.5.0)
DEFAULT_EVAL_DATASET_PATH = EVAL_DATASETS_DIR / "Partially_Hybrid_PQC_Auth_qa.jsonl"
DEFAULT_EVAL_MAX_WORKERS = 1
DEFAULT_EVAL_RAGAS_TIMEOUT = 180
DEFAULT_EVAL_RAGAS_MAX_RETRIES = 5
DEFAULT_EVAL_RAGAS_MAX_WAIT = 60
EVAL_RETRIEVAL_MODES = {
    "dense_only": {"use_hybrid": False, "use_reranker": False},
    "hybrid_rrf": {"use_hybrid": True, "use_reranker": False},
    "hybrid_reranked": {"use_hybrid": True, "use_reranker": True},
}

# Regression Benchmarking Parameters (Phase 4 / v0.5.0)
DEFAULT_EVAL_BASELINE_REPORT_PATH = EVAL_RESULTS_DIR / "Partially_Hybrid_PQC_Auth_eval_report.json"
DEFAULT_EVAL_BENCHMARK_REPORT_PATH = EVAL_RESULTS_DIR / "Partially_Hybrid_PQC_Auth_benchmark_report.json"
DEFAULT_EVAL_BENCHMARK_SUMMARY_PATH = EVAL_RESULTS_DIR / "Partially_Hybrid_PQC_Auth_benchmark_summary.md"
DEFAULT_EVAL_MAX_REGRESSION_DELTA = 0.05
DEFAULT_EVAL_MIN_VALID_RATIO = 0.75
DEFAULT_EVAL_THRESHOLDS = {
    "dense_only": {
        "faithfulness": 0.85,
        "answer_relevancy": 0.75,
        "context_recall": 0.75,
        "context_precision": 0.55,
    },
    "hybrid_rrf": {
        "faithfulness": 0.90,
        "answer_relevancy": 0.80,
        "context_recall": 0.85,
        "context_precision": 0.65,
    },
    "hybrid_reranked": {
        "faithfulness": 0.90,
        "answer_relevancy": 0.80,
        "context_recall": 0.85,
        "context_precision": 0.70,
    },
    "default": {
        "faithfulness": 0.85,
        "answer_relevancy": 0.75,
        "context_recall": 0.75,
        "context_precision": 0.55,
    },
}


def get_active_api_key() -> str:
    """Returns the active Gemini or Google API key from env, st.secrets, or config."""
    return (
        get_config_value("GEMINI_API_KEY")
        or get_config_value("GOOGLE_API_KEY")
        or (GEMINI_API_KEY or "").strip()
    )


def is_api_key_configured() -> bool:
    """Check if a valid Gemini/Google API key is present in environment or config."""
    key = get_active_api_key()
    return bool(key and not key.startswith("your_"))


def _is_configured_value(value: str) -> bool:
    cleaned = (value or "").strip()
    return bool(cleaned and not cleaned.startswith("your_"))


def is_supabase_configured() -> bool:
    """Check if Supabase URL and service role key are configured."""
    url = get_config_value("SUPABASE_URL", SUPABASE_URL)
    key = get_config_value("SUPABASE_SERVICE_ROLE_KEY", SUPABASE_SERVICE_ROLE_KEY)
    return _is_configured_value(url) and _is_configured_value(key)


def is_qdrant_configured() -> bool:
    """Check if Qdrant URL and API key are configured."""
    url = get_config_value("QDRANT_URL", QDRANT_URL)
    key = get_config_value("QDRANT_API_KEY", QDRANT_API_KEY)
    return _is_configured_value(url) and _is_configured_value(key)


def is_pgvector_configured() -> bool:
    """Check if Supabase pgvector should handle multi-tenant vector indexing/search."""
    if not is_supabase_configured():
        return False
    backend = get_config_value("VECTOR_BACKEND", VECTOR_BACKEND).lower()
    if backend == "pgvector":
        return True
    if backend == "qdrant" and is_qdrant_configured():
        return False
    return not is_qdrant_configured()


def get_active_vector_backend() -> str:
    """Return active vector backend name: 'pgvector', 'qdrant', or 'chroma'."""
    if is_pgvector_configured():
        return "pgvector"
    if is_qdrant_configured():
        return "qdrant"
    return "chroma"


def is_jwt_configured() -> bool:
    """Check if a valid JWT signing secret is configured."""
    secret = get_config_value("JWT_SECRET_KEY", JWT_SECRET_KEY)
    return _is_configured_value(secret)

