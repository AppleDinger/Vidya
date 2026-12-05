"""
Diagnostic script to inspect available Gemini models, context/output token limits,
and live Free Tier / API quota status for Vidya's configured LLM and embedding models.

Usage:
    python tests/check_gemini_quota.py
    python tests/check_gemini_quota.py --all-models
"""

import argparse
import re
import sys
from pathlib import Path

from google import genai

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.config import (  # noqa: E402
    AVAILABLE_EMBEDDING_MODELS,
    AVAILABLE_LLM_MODELS,
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_LLM_MODEL,
    get_active_api_key,
    is_api_key_configured,
)


def _format_rate_error(exc: Exception) -> str:
    """Extracts concise quota metric, limit, and retry delay from a GenAI error."""
    msg = str(exc)
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        limit_match = re.search(r"'quotaValue':\s*'([^']+)'", msg)
        metric_match = re.search(r"'quotaId':\s*'([^']+)'", msg)
        retry_match = re.search(r"'retryDelay':\s*'([^']+)'", msg)
        parts = ["429 QUOTA EXCEEDED"]
        if metric_match:
            parts.append(f"quota={metric_match.group(1)}")
        if limit_match:
            parts.append(f"limit={limit_match.group(1)}")
        if retry_match:
            parts.append(f"retry_in={retry_match.group(1)}")
        return " | ".join(parts)
    if "404" in msg or "NOT_FOUND" in msg:
        return "404 NOT_FOUND (model unavailable on this key)"
    if "503" in msg or "UNAVAILABLE" in msg:
        return "503 UNAVAILABLE (transient high demand)"
    return msg[:140]


def check_models_and_quotas(show_all: bool = False) -> None:
    """Lists model token limits and probes Vidya's configured LLM & embedding models."""
    if not is_api_key_configured():
        print("ERROR: GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured in .env")
        sys.exit(1)

    client = genai.Client(api_key=get_active_api_key())

    print("=" * 72)
    print("Vidya — Gemini API Model, Token Limit & Quota Diagnostics")
    print("=" * 72)
    print(f"Default LLM       : {DEFAULT_LLM_MODEL}")
    print(f"Default Embedding : {DEFAULT_EMBEDDING_MODEL}")
    print("Live usage portal : https://ai.dev/rate-limit (Google does not expose")
    print("                    exact remaining daily counts via API, only limits & 429s)\n")

    print("--- 1. Model Context & Output Token Limits ---")
    models = list(client.models.list())
    target_names = set(AVAILABLE_LLM_MODELS) | {
        DEFAULT_LLM_MODEL,
        DEFAULT_EMBEDDING_MODEL.removeprefix("models/"),
    }

    for m in models:
        short_name = (m.name or "").removeprefix("models/")
        if not show_all and short_name not in target_names:
            continue
        actions = ", ".join(m.supported_actions or [])
        in_tok = getattr(m, "input_token_limit", "N/A")
        out_tok = getattr(m, "output_token_limit", "N/A")
        print(f"  • {short_name:<30} | in_tokens={in_tok} | out_tokens={out_tok} | actions=[{actions}]")

    print("\n--- 2. Live Quota Probe (1-token ping) ---")
    llm_candidates = list(dict.fromkeys([DEFAULT_LLM_MODEL, *AVAILABLE_LLM_MODELS]))
    for model_name in llm_candidates:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents="ping",
                config={"max_output_tokens": 5},
            )
            usage = getattr(resp, "usage_metadata", None)
            tok_info = ""
            if usage:
                tok_info = f" (prompt_tokens={usage.prompt_token_count}, total={usage.total_token_count})"
            print(f"  [OK]   {model_name:<28} -> Active & ready{tok_info}")
        except Exception as exc:
            print(f"  [FAIL] {model_name:<28} -> {_format_rate_error(exc)}")

    print("\n--- 3. Embedding Model Probe ---")
    embed_candidates = list(dict.fromkeys([DEFAULT_EMBEDDING_MODEL, *AVAILABLE_EMBEDDING_MODELS]))
    for emb_model in embed_candidates:
        try:
            emb_resp = client.models.embed_content(
                model=emb_model,
                contents="Vidya quota check",
            )
            dims = len(emb_resp.embeddings[0].values) if emb_resp.embeddings else "unknown"
            print(f"  [OK]   {emb_model:<32} -> Active (dims={dims})")
        except Exception as exc:
            print(f"  [FAIL] {emb_model:<32} -> {_format_rate_error(exc)}")

    print("\n--- 4. Local Token Counter Sanity (count_tokens) ---")
    try:
        cnt = client.models.count_tokens(
            model=DEFAULT_LLM_MODEL,
            contents="Sample Vidya RAG prompt for token budgeting.",
        )
        print(f"  count_tokens({DEFAULT_LLM_MODEL}): {cnt.total_tokens} tokens")
    except Exception as exc:
        print(f"  count_tokens failed: {_format_rate_error(exc)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check Gemini model token limits and live quota status.")
    parser.add_argument(
        "--all-models",
        action="store_true",
        help="List all Gemini models returned by the API, not just Vidya's configured models.",
    )
    args = parser.parse_args()
    check_models_and_quotas(show_all=args.all_models)
