"""
Configuration Module for Vidya RAG System.

Centralizes environment variables, model identifiers, chunking parameters,
and directory paths for reproducible and maintainable execution.
"""

import os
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

# Ensure data directories exist
DATA_DIR.mkdir(exist_ok=True)
CHROMA_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)
EVAL_DATASETS_DIR.mkdir(exist_ok=True)
EVAL_RESULTS_DIR.mkdir(exist_ok=True)

# Load environment variables from .env file
load_dotenv(dotenv_path=BASE_DIR / ".env")

# API Keys & Secrets
# Prioritize GEMINI_API_KEY, with fallback to GOOGLE_API_KEY
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")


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
}

_raw_llm = os.getenv("GEMINI_MODEL_NAME", "gemini-2.5-flash").strip()
DEFAULT_LLM_MODEL = _LEGACY_LLM_ALIASES.get(_raw_llm, _raw_llm)
AVAILABLE_LLM_MODELS = [
    "gemini-2.5-flash",
    "gemini-3-flash-preview",
    "gemini-flash-latest",
]
# models/gemini-embedding-001 delivers state-of-the-art retrieval performance
_raw_embed = os.getenv("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001").strip()
DEFAULT_EMBEDDING_MODEL = _LEGACY_EMBEDDING_ALIASES.get(_raw_embed, _raw_embed)
AVAILABLE_EMBEDDING_MODELS = [
    "models/gemini-embedding-001",
    "models/gemini-embedding-2",
    "models/gemini-embedding-2-preview",
]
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
    """Returns the active Gemini or Google API key from environment."""
    return (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "") or GEMINI_API_KEY).strip()


def is_api_key_configured() -> bool:
    """Check if a valid Gemini/Google API key is present in environment or config."""
    key = get_active_api_key()
    return bool(key and not key.startswith("your_"))

