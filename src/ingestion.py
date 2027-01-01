"""
Ingestion & Vector Storage Pipeline for Vidya.

Handles PDF loading, token-aware document chunking using RecursiveCharacterTextSplitter,
embedding generation with Google Gemini text-embedding-004, and persistent ChromaDB indexing.
"""

from dataclasses import dataclass, field
import hashlib
import math
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, List, Optional

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma
from qdrant_client import QdrantClient, models
from langchain_qdrant import QdrantVectorStore

from src.config import (
    AVAILABLE_EMBEDDING_MODELS,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_LLM_MODEL,
    DEFAULT_TEMPERATURE,
    CHROMA_DIR,
    EMBEDDING_DIMENSIONS,
    QDRANT_API_KEY,
    QDRANT_COLLECTION_NAME,
    QDRANT_URL,
    SUMMARIES_DIR,
    get_active_api_key,
    get_config_value,
    is_qdrant_configured,
    normalize_embedding_model,
)



def sanitize_text(text: Any) -> str:
    """Strip NUL bytes (\\x00) and invalid lone UTF-16 surrogates for Postgres/JSON/UTF-8 safety."""
    if text is None:
        return ""
    raw = text if isinstance(text, str) else str(text)
    cleaned = raw.replace("\x00", "")
    try:
        cleaned.encode("utf-8")
    except UnicodeEncodeError:
        cleaned = cleaned.encode("utf-8", errors="ignore").decode("utf-8")
    return cleaned


def sanitize_json_value(value: Any) -> Any:
    """Recursively sanitize strings and non-finite floats in JSON-serializable payloads."""
    if isinstance(value, str):
        return sanitize_text(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {
            (sanitize_text(k) if isinstance(k, str) else k): sanitize_json_value(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [sanitize_json_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(sanitize_json_value(item) for item in value)
    return value


def sanitize_metadata(metadata: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Return a sanitized metadata dict safe for PostgreSQL JSONB and vector payloads."""
    if not metadata:
        return {}
    sanitized = sanitize_json_value(dict(metadata))
    return sanitized if isinstance(sanitized, dict) else {}


def _sanitize_documents(documents: List[Document], drop_empty: bool = False) -> List[Document]:
    """Sanitize page_content and metadata across Document objects."""
    sanitized: List[Document] = []
    for doc in documents:
        clean_content = sanitize_text(doc.page_content)
        if drop_empty and not clean_content.strip():
            continue
        sanitized.append(
            Document(
                page_content=clean_content,
                metadata=sanitize_metadata(doc.metadata),
            )
        )
    return sanitized


def extract_text_content(raw: Any) -> str:
    """Extract clean plain/markdown text from string or LangChain multimodal block lists."""
    if raw is None:
        return ""
    if isinstance(raw, str):
        return sanitize_text(raw).strip()
    if isinstance(raw, dict):
        if "text" in raw:
            return sanitize_text(raw.get("text") or "").strip()
        if "content" in raw:
            return extract_text_content(raw.get("content"))
        return sanitize_text(raw).strip()
    if isinstance(raw, list):
        parts: List[str] = []
        for item in raw:
            text_part = extract_text_content(item)
            if text_part:
                parts.append(text_part)
        return "\n\n".join(parts).strip()
    return sanitize_text(raw).strip()


class IngestionCancelledError(RuntimeError):
    """Raised when a background PDF ingestion job is cancelled by the user or on sign-out."""


def load_pdf(file_path: str | Path) -> List[Document]:
    """
    Extracts text and metadata from a PDF file using PyPDFLoader.

    Args:
        file_path: Filesystem path to the PDF document.

    Returns:
        List of Document objects with normalized 1-indexed page numbers.
    """
    path_obj = Path(file_path)
    if not path_obj.exists():
        raise FileNotFoundError(f"PDF file not found at: {file_path}")

    loader = PyPDFLoader(str(path_obj))
    raw_docs = loader.load()
    clean_name = sanitize_text(path_obj.name)

    # Normalize metadata:
    # 1. Strictly use 1-based physical page index (ignoring any logical PDF /PageLabels).
    # 2. Extract clean file basename rather than full absolute path.
    # 3. Strip NUL bytes and lone UTF-16 surrogates from extracted PDF text and metadata.
    for page_idx, doc in enumerate(raw_docs, start=1):
        doc.page_content = sanitize_text(doc.page_content)
        clean_meta = sanitize_metadata(doc.metadata)
        clean_meta.pop("page_label", None)
        clean_meta["page"] = page_idx
        clean_meta["file_name"] = clean_name
        clean_meta["source"] = clean_name
        doc.metadata = clean_meta

    return raw_docs


def chunk_documents(
    documents: List[Document],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[Document]:
    """
    Splits loaded documents into semantically coherent chunks using RecursiveCharacterTextSplitter.

    WHY RECURSIVE CHARACTER TEXT SPLITTER?
    --------------------------------------
    1. Preserves Semantic Hierarchy: It recursively tries splitting along paragraphs ("\\n\\n"),
       then sentences ("\\n"), then words (" "), and finally characters (""). This prevents cutting
       sentences or arguments in half.
    2. Token Budgeting: 1000 characters corresponds to ~200-250 English tokens, which is the sweet spot
       for embedding density (neither too sparse nor losing granular details).
    3. Overlap Safeguard: 200 characters (~40-50 tokens) ensures that concepts crossing boundary
       points are retained in both adjacent vectors, eliminating retrieval blindness at chunk seams.

    Args:
        documents: Raw page-level Document objects.
        chunk_size: Maximum character length of each chunk.
        chunk_overlap: Overlap length in characters between adjacent chunks.

    Returns:
        List of split Document chunks with chunk_index and lineage metadata.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", " ", ""],
        length_function=len,
        is_separator_regex=False,
    )

    sanitized_docs = _sanitize_documents(documents)
    chunks = splitter.split_documents(sanitized_docs)

    # Enrich metadata with chunk identifiers for transparent inspectability in UI
    for idx, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = idx + 1
        chunk.metadata["total_chunks"] = len(chunks)

    return chunks


class _ResilientGoogleEmbeddings(GoogleGenerativeAIEmbeddings):
    """Adds transient 500/429/network retry with exponential backoff."""

    @staticmethod
    def _is_transient_error(exc: Exception) -> bool:
        err_msg = str(exc).lower()
        return any(
            token in err_msg
            for token in (
                "500",
                "429",
                "503",
                "internal",
                "resource_exhausted",
                "getaddrinfo",
                "11001",
                "connection",
                "timeout",
                "temporarily unavailable",
            )
        )

    def _run_with_retry(self, method_name: str, payload, *args, **kwargs):
        for attempt in range(4):
            try:
                if attempt == 0:
                    target = getattr(super(), method_name)
                    return target(payload, *args, **kwargs)
                fresh = GoogleGenerativeAIEmbeddings(
                    model=self.model,
                    google_api_key=self.google_api_key,
                )
                return getattr(fresh, method_name)(payload, *args, **kwargs)
            except Exception as exc:
                if self._is_transient_error(exc) and attempt < 3:
                    time.sleep(min(8, 2 ** attempt))
                else:
                    raise

    def embed_query(self, text: str, *args, **kwargs) -> List[float]:
        clean_text = text.strip() if isinstance(text, str) else str(text)
        return self._run_with_retry("embed_query", clean_text, *args, **kwargs)

    def embed_documents(self, texts: List[str], *args, **kwargs) -> List[List[float]]:
        clean_texts = [t.strip() if isinstance(t, str) else str(t) for t in texts]
        return self._run_with_retry("embed_documents", clean_texts, *args, **kwargs)


def get_embeddings(
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
) -> GoogleGenerativeAIEmbeddings:
    """
    Initializes Google Gemini embedding model (default: models/gemini-embedding-001).
    """
    active_api_key = api_key or get_active_api_key()
    if not active_api_key:
        raise ValueError("Gemini/Google API key must be provided or configured in .env")

    return _ResilientGoogleEmbeddings(
        model=normalize_embedding_model(model_name or DEFAULT_EMBEDDING_MODEL),
        google_api_key=active_api_key,
    )


def _clear_collection_entries(
    persist_directory: str | Path,
    collection_name: str,
    embeddings: GoogleGenerativeAIEmbeddings,
) -> None:
    """Deletes existing collection or entries in Chroma without tripping Windows file locks."""
    try:
        import chromadb

        client = chromadb.PersistentClient(path=str(persist_directory))
        existing_names = [col.name for col in client.list_collections()]
        if collection_name in existing_names:
            client.delete_collection(collection_name)
    except Exception:
        try:
            existing = Chroma(
                persist_directory=str(persist_directory),
                collection_name=collection_name,
                embedding_function=embeddings,
            )
            existing_ids = existing.get().get("ids") or []
            if existing_ids:
                existing.delete(ids=existing_ids)
        except Exception:
            clear_vectorstore(persist_directory)


def create_or_update_vectorstore(
    chunks: List[Document],
    persist_directory: str | Path = CHROMA_DIR,
    collection_name: str = "vidya_collection",
    api_key: Optional[str] = None,
    batch_size: int = 80,
    replace_existing: bool = False,
    embedding_model: Optional[str] = None,
) -> Chroma:
    """
    Generates Google Gemini embeddings and persists chunks into a ChromaDB vector store.

    Batches chunks with rate-limit backoff for per-minute limits and fast fallback across
    available Gemini embedding models when a per-day Free Tier limit is exhausted.

    Args:
        chunks: List of split Document chunks.
        persist_directory: Local disk path to store ChromaDB files.
        collection_name: Unique collection identifier in Chroma.
        api_key: Gemini/Google API Key (falls back to environment variable).
        batch_size: Maximum chunks per embedding batch.
        replace_existing: If True, clears existing documents in the collection before indexing.
        embedding_model: Preferred embedding model (defaults to DEFAULT_EMBEDDING_MODEL).

    Returns:
        Configured Chroma vectorstore instance.
    """
    sanitized_chunks = _sanitize_documents(chunks, drop_empty=True)
    if not sanitized_chunks:
        raise ValueError("Cannot index empty document chunks.")

    primary_model = embedding_model or DEFAULT_EMBEDDING_MODEL
    candidates = (
        list(dict.fromkeys([primary_model, *AVAILABLE_EMBEDDING_MODELS]))
        if replace_existing
        else [primary_model]
    )

    last_exc: Optional[Exception] = None
    for candidate_model in candidates:
        embeddings = get_embeddings(api_key=api_key, model_name=candidate_model)
        if replace_existing:
            _clear_collection_entries(persist_directory, collection_name, embeddings)

        vectorstore: Optional[Chroma] = None
        try:
            for start in range(0, len(sanitized_chunks), batch_size):
                batch = sanitized_chunks[start : start + batch_size]
                for attempt in range(3):
                    try:
                        if vectorstore is None:
                            vectorstore = Chroma.from_documents(
                                documents=batch,
                                embedding=embeddings,
                                persist_directory=str(persist_directory),
                                collection_name=collection_name,
                                collection_metadata={"embedding_model": candidate_model},
                            )
                        else:
                            vectorstore.add_documents(batch)
                        break
                    except Exception as exc:
                        err_msg = str(exc)
                        is_daily_limit = "PerDay" in err_msg or "RequestsPerDay" in err_msg
                        is_rate_limit = "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg
                        if is_rate_limit and not is_daily_limit and attempt < 2:
                            time.sleep(15 * (attempt + 1))
                        else:
                            raise
            assert vectorstore is not None
            return vectorstore
        except Exception as exc:
            last_exc = exc
            err_msg = str(exc)
            if replace_existing and ("429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg):
                continue
            raise

    assert last_exc is not None
    raise last_exc


def get_vectorstore(
    persist_directory: str | Path = CHROMA_DIR,
    collection_name: str = "vidya_collection",
    api_key: Optional[str] = None,
    embedding_model: Optional[str] = None,
) -> Chroma:
    """
    Retrieves a reference to an already existing ChromaDB vectorstore using the
    embedding model recorded on the collection (or DEFAULT_EMBEDDING_MODEL).
    """
    resolved_model = embedding_model
    if resolved_model is None and Path(persist_directory).exists():
        try:
            import chromadb

            client = chromadb.PersistentClient(path=str(persist_directory))
            col = client.get_collection(collection_name)
            if col.metadata and col.metadata.get("embedding_model"):
                resolved_model = col.metadata["embedding_model"]
        except Exception:
            pass

    embeddings = get_embeddings(api_key=api_key, model_name=resolved_model)

    return Chroma(
        persist_directory=str(persist_directory),
        collection_name=collection_name,
        embedding_function=embeddings,
    )


def get_all_documents_from_vectorstore(vectorstore: Chroma) -> List[Document]:
    """
    Reconstructs persisted Document objects from a ChromaDB collection.

    Used to initialize sparse lexical retrievers (BM25) from disk-persisted
    vector stores across sessions and inside the MCP server without re-uploading PDFs.

    Args:
        vectorstore: Active Chroma vectorstore instance.

    Returns:
        List of Document objects with their stored page_content and metadata.
    """
    collection_data = vectorstore.get(include=["documents", "metadatas"])
    raw_texts = collection_data.get("documents") or []
    raw_metadatas = collection_data.get("metadatas") or []

    docs: List[Document] = []
    for idx, text in enumerate(raw_texts):
        if text is None:
            continue
        meta = raw_metadatas[idx] if idx < len(raw_metadatas) and raw_metadatas[idx] else {}
        docs.append(Document(page_content=text, metadata=dict(meta)))

    return docs


def clear_vectorstore(persist_directory: str | Path = CHROMA_DIR) -> None:
    """
    Safely deletes persisted ChromaDB data to allow fresh re-indexing.
    Falls back to deleting collection entries if Windows holds an open SQLite handle.
    """
    dir_path = Path(persist_directory)
    if dir_path.exists():
        try:
            shutil.rmtree(dir_path)
        except PermissionError:
            import chromadb

            client = chromadb.PersistentClient(path=str(dir_path))
            for col in client.list_collections():
                client.delete_collection(col.name)
    dir_path.mkdir(parents=True, exist_ok=True)


# ==============================================================================
# Phase 06: Scoped Qdrant Ingestion & Payload Indexing (VEC-01)
# ==============================================================================


def get_qdrant_client(
    url: Optional[str] = None,
    api_key: Optional[str] = None,
) -> QdrantClient:
    """Initialize a QdrantClient gated by is_qdrant_configured()."""
    if not url and not api_key and not is_qdrant_configured():
        raise ValueError("QDRANT_URL and QDRANT_API_KEY must be configured in .env")
    resolved_url = (url or get_config_value("QDRANT_URL", QDRANT_URL)).strip()
    resolved_key = (api_key or get_config_value("QDRANT_API_KEY", QDRANT_API_KEY)).strip()
    if not resolved_url or not resolved_key:
        raise ValueError("QDRANT_URL and QDRANT_API_KEY must be non-empty.")
    return QdrantClient(url=resolved_url, api_key=resolved_key)


def ensure_qdrant_payload_indexes(
    client: QdrantClient,
    collection_name: str = QDRANT_COLLECTION_NAME,
) -> None:
    """Create KEYWORD payload indexes on metadata.user_id and metadata.document_id."""
    for field_name in ("metadata.user_id", "metadata.document_id"):
        client.create_payload_index(
            collection_name=collection_name,
            field_name=field_name,
            field_schema=models.PayloadSchemaType.KEYWORD,
        )


def ensure_qdrant_collection(
    client: QdrantClient,
    collection_name: str = QDRANT_COLLECTION_NAME,
    vector_size: int = 3072,
) -> None:
    """Create the Qdrant collection if absent and ensure KEYWORD payload indexes."""
    if not client.collection_exists(collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config=models.VectorParams(
                size=vector_size,
                distance=models.Distance.COSINE,
            ),
        )
    ensure_qdrant_payload_indexes(client, collection_name=collection_name)


def _prepare_scoped_chunks(
    chunks: List[Document],
    user_id: str,
    document_id: str,
    file_name: Optional[str] = None,
) -> tuple[List[Document], List[str], List[int]]:
    """Sanitize chunks/metadata and attach tenant scoping + deterministic UUID5 IDs."""
    clean_file_name = sanitize_text(file_name) if file_name else None
    enriched: List[Document] = []
    chunk_ids: List[str] = []
    chunk_indices: List[int] = []
    for idx, chunk in enumerate(chunks):
        clean_content = sanitize_text(chunk.page_content)
        if not clean_content.strip():
            continue
        meta = sanitize_metadata(chunk.metadata)
        chunk_index = int(meta.get("chunk_index", idx + 1) or (idx + 1))
        meta["user_id"] = user_id
        meta["document_id"] = document_id
        meta["chunk_index"] = chunk_index
        if clean_file_name and not meta.get("file_name"):
            meta["file_name"] = clean_file_name
        enriched.append(Document(page_content=clean_content, metadata=meta))
        chunk_indices.append(chunk_index)
        chunk_ids.append(
            str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{user_id}:{document_id}:{chunk_index}:{idx}"))
        )
    return enriched, chunk_ids, chunk_indices


def upsert_document_chunks_qdrant(
    client: QdrantClient,
    chunks: List[Document],
    embeddings,
    user_id: str,
    document_id: str,
    collection_name: str = QDRANT_COLLECTION_NAME,
    vector_size: Optional[int] = None,
    file_name: Optional[str] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> int:
    """Stamp tenant/document metadata on chunks and upsert into Qdrant."""
    clean_user = (user_id or "").strip()
    clean_doc = (document_id or "").strip()
    if not clean_user or not clean_doc:
        raise ValueError("Both user_id and document_id are required for Qdrant upsert.")
    if not chunks:
        return 0

    enriched, point_ids, _ = _prepare_scoped_chunks(
        chunks=chunks,
        user_id=clean_user,
        document_id=clean_doc,
        file_name=file_name,
    )
    if not enriched:
        return 0

    resolved_size = vector_size
    if not client.collection_exists(collection_name):
        if resolved_size is None:
            emb_model_name = getattr(embeddings, "model", None) or ""
            resolved_size = EMBEDDING_DIMENSIONS.get(emb_model_name)
        if resolved_size is None:
            probe_vec = embeddings.embed_query("dimension probe")
            resolved_size = len(probe_vec)

        ensure_qdrant_collection(
            client,
            collection_name=collection_name,
            vector_size=resolved_size,
        )
    else:
        ensure_qdrant_payload_indexes(client, collection_name=collection_name)

    vectorstore = QdrantVectorStore(
        client=client,
        collection_name=collection_name,
        embedding=embeddings,
    )
    batch_size = 80
    total_chunks = len(enriched)
    for start in range(0, total_chunks, batch_size):
        if cancel_check is not None and cancel_check():
            raise IngestionCancelledError("Background upload cancelled.")
        batch = enriched[start : start + batch_size]
        vectorstore.add_documents(
            batch,
            ids=point_ids[start : start + batch_size],
        )
        if progress_callback is not None:
            progress_callback(min(start + len(batch), total_chunks), total_chunks)
    return total_chunks


def delete_document_chunks_qdrant(
    client: QdrantClient,
    user_id: str,
    document_id: str,
    collection_name: str = QDRANT_COLLECTION_NAME,
) -> None:
    """Delete Qdrant points matching both metadata.user_id and metadata.document_id."""
    clean_user = (user_id or "").strip()
    clean_doc = (document_id or "").strip()
    if not clean_user or not clean_doc:
        raise ValueError("Both user_id and document_id are required for Qdrant delete.")
    if not client.collection_exists(collection_name):
        return

    client.delete(
        collection_name=collection_name,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="metadata.user_id",
                        match=models.MatchValue(value=clean_user),
                    ),
                    models.FieldCondition(
                        key="metadata.document_id",
                        match=models.MatchValue(value=clean_doc),
                    ),
                ]
            )
        ),
    )


def format_pgvector_literal(vector: List[float]) -> str:
    """Serialize a float vector into PostgreSQL pgvector/halfvec literal syntax."""
    return "[" + ",".join(repr(float(v)) for v in vector) + "]"


def upsert_document_chunks_pgvector(
    client: Any,
    chunks: List[Document],
    embeddings: Any,
    user_id: str,
    document_id: str,
    file_name: Optional[str] = None,
    batch_size: int = 80,
    cancel_check: Optional[Callable[[], bool]] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> int:
    """Stamp tenant/document metadata on chunks, embed in batches, and upsert into Supabase pgvector."""
    clean_user = (user_id or "").strip()
    clean_doc = (document_id or "").strip()
    if not clean_user or not clean_doc:
        raise ValueError("Both user_id and document_id are required for pgvector upsert.")
    if not chunks:
        return 0

    enriched, chunk_ids, chunk_indices = _prepare_scoped_chunks(
        chunks=chunks,
        user_id=clean_user,
        document_id=clean_doc,
        file_name=file_name,
    )
    if not enriched:
        return 0

    total_chunks = len(enriched)
    for start in range(0, total_chunks, batch_size):
        if cancel_check is not None and cancel_check():
            raise IngestionCancelledError("Background upload cancelled.")
        batch_docs = enriched[start : start + batch_size]
        batch_ids = chunk_ids[start : start + batch_size]
        batch_indices = chunk_indices[start : start + batch_size]
        batch_texts = [doc.page_content for doc in batch_docs]
        vectors = None
        for attempt in range(3):
            if cancel_check is not None and cancel_check():
                raise IngestionCancelledError("Background upload cancelled.")
            try:
                vectors = embeddings.embed_documents(batch_texts)
                break
            except Exception as exc:
                err_str = str(exc)
                if ("429" in err_str or "RESOURCE_EXHAUSTED" in err_str) and attempt < 2:
                    m = re.search(r"retry in (\d+(?:\.\d+)?)s", err_str, re.IGNORECASE)
                    wait_s = min(max(15.0, (float(m.group(1)) + 2.0) if m else 30.0), 65.0)
                    deadline = time.monotonic() + wait_s
                    while time.monotonic() < deadline:
                        if cancel_check is not None and cancel_check():
                            raise IngestionCancelledError("Background upload cancelled.")
                        time.sleep(0.25)
                else:
                    raise
        if cancel_check is not None and cancel_check():
            raise IngestionCancelledError("Background upload cancelled.")
        rows = [
            {
                "id": pid,
                "user_id": clean_user,
                "document_id": clean_doc,
                "chunk_index": cidx,
                "content": doc.page_content,
                "metadata": doc.metadata,
                "embedding": format_pgvector_literal(vec),
            }
            for pid, cidx, doc, vec in zip(batch_ids, batch_indices, batch_docs, vectors or [])
        ]
        client.table("document_chunks").upsert(rows, on_conflict="id").execute()
        if progress_callback is not None:
            progress_callback(min(start + len(batch_docs), total_chunks), total_chunks)

    return total_chunks


def delete_document_chunks_pgvector(
    client: Any,
    user_id: str,
    document_id: str,
) -> None:
    """Delete Supabase pgvector rows matching both user_id and document_id."""
    clean_user = (user_id or "").strip()
    clean_doc = (document_id or "").strip()
    if not clean_user or not clean_doc:
        raise ValueError("Both user_id and document_id are required for pgvector delete.")
    client.table("document_chunks").delete().eq("user_id", clean_user).eq("document_id", clean_doc).execute()


def _select_summary_sample_chunks(chunks: List[Document], max_samples: int = 12) -> List[Document]:
    """Select intro, middle, and conclusion chunks for grounded broad summarization."""
    if len(chunks) <= max_samples:
        return list(chunks)

    head_indices = list(range(min(6, len(chunks))))
    tail_start = max(6, len(chunks) - 3)
    tail_indices = list(range(tail_start, len(chunks)))
    mid_span = tail_start - 6
    mid_indices: List[int] = []
    if mid_span > 0:
        step = max(1, mid_span // 3)
        mid_indices = list(range(6, tail_start, step))[:3]

    seen: set[int] = set()
    selected: List[Document] = []
    for idx in head_indices + mid_indices + tail_indices:
        if idx not in seen:
            seen.add(idx)
            selected.append(chunks[idx])
    return selected[:max_samples]


def _build_extractive_fallback_summary(file_name: str, sampled: List[Document]) -> str:
    """Build a deterministic [Page X]-grounded summary when LLM synthesis is unavailable."""
    safe_name = sanitize_text(file_name)
    lines = [
        f"# Broad Summary: {safe_name}",
        "",
        "## Representative Document Excerpts",
    ]
    for doc in sampled[:6]:
        page = sanitize_json_value((doc.metadata or {}).get("page", "N/A"))
        snippet = " ".join(sanitize_text(doc.page_content or "").split())[:320]
        if snippet:
            lines.append(f"- **[Page {page}]** {snippet}...")
    return "\n".join(lines).strip()


def generate_broad_summary_file(
    chunks: List[Document],
    file_name: str,
    output_dir: Path = SUMMARIES_DIR,
    file_hash: Optional[str] = None,
    model_name: str = DEFAULT_LLM_MODEL,
    api_key: Optional[str] = None,
) -> tuple[Path, Document]:
    """
    Generate and persist a grounded broad summary markdown file for a newly added PDF,
    and return (summary_path, summary_document) for vector indexing.
    """
    if not chunks:
        raise ValueError("Cannot generate a broad summary from empty chunks.")

    safe_file_name = sanitize_text(file_name)
    sampled = _select_summary_sample_chunks(chunks)
    excerpts = "\n\n".join(
        f"[Page {sanitize_json_value((doc.metadata or {}).get('page', 'N/A'))}]\n{sanitize_text(doc.page_content).strip()}"
        for doc in sampled
        if sanitize_text(doc.page_content).strip()
    )

    resolved_key = (api_key or get_active_api_key() or "").strip()
    summary_body = ""
    if resolved_key and not resolved_key.startswith("your_"):
        try:
            llm = ChatGoogleGenerativeAI(
                model=model_name or DEFAULT_LLM_MODEL,
                temperature=DEFAULT_TEMPERATURE,
                google_api_key=resolved_key,
            )
            prompt = (
                f"You are Vidya. Write a concise, strictly grounded broad summary of '{safe_file_name}' "
                "using ONLY the provided excerpts. Cover: (1) Topic & Objective, (2) Methodology / Architecture, "
                "and (3) Key Findings / Conclusions. Cite [Page X] for every claim.\n\n"
                f"Excerpts:\n{excerpts[:18000]}"
            )
            resp = llm.invoke(prompt)
            summary_body = extract_text_content(getattr(resp, "content", resp))
        except Exception:
            summary_body = ""

    if not summary_body:
        summary_body = _build_extractive_fallback_summary(safe_file_name, sampled)
    summary_body = sanitize_text(summary_body)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(safe_file_name).stem).strip("_") or "document"
    suffix = f"_{file_hash[:8]}" if file_hash else ""
    summary_path = output_dir / f"{safe_stem}{suffix}_summary.md"

    tmp_path = summary_path.with_suffix(".md.tmp")
    tmp_path.write_text(summary_body, encoding="utf-8")
    os.replace(tmp_path, summary_path)

    total_chunks = max(
        int((chunks[0].metadata or {}).get("total_chunks", len(chunks)) or len(chunks)),
        len(chunks),
    )
    summary_doc = Document(
        page_content=sanitize_text(f"[Document Overview & Broad Summary of {safe_file_name}]\n\n{summary_body}"),
        metadata=sanitize_metadata({
            "source": safe_file_name,
            "file_name": safe_file_name,
            "page": 1,
            "chunk_index": 0,
            "total_chunks": total_chunks,
            "doc_type": "broad_summary",
            "summary_path": str(summary_path),
        }),
    )
    return summary_path, summary_doc


@dataclass
class BackgroundUploadJob:
    """Thread-safe state container for a background PDF upload & indexing task."""

    job_id: str
    user_id: str
    target_chat_id: str
    target_chat_title: str
    file_names: List[str]
    status: str = "running"  # running | completed | cancelled | failed
    stage: str = "Queued"
    progress: float = 0.0
    error: str = ""
    total_pages: int = 0
    total_chunks: int = 0
    created_doc_ids: List[str] = field(default_factory=list)
    attached_doc_ids: List[str] = field(default_factory=list)
    synced_in_ui: bool = False
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def snapshot(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "user_id": self.user_id,
            "target_chat_id": self.target_chat_id,
            "target_chat_title": self.target_chat_title,
            "file_names": list(self.file_names),
            "status": self.status,
            "stage": self.stage,
            "progress": float(self.progress),
            "error": self.error,
            "total_pages": int(self.total_pages),
            "total_chunks": int(self.total_chunks),
            "created_doc_ids": list(self.created_doc_ids),
            "attached_doc_ids": list(self.attached_doc_ids),
            "synced_in_ui": bool(self.synced_in_ui),
        }


class BackgroundUploadManager:
    """Coordinates non-blocking PDF ingestion across chat switches; cancels only manually or on logout."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, BackgroundUploadJob] = {}
        self._threads: dict[str, threading.Thread] = {}

    def _update_job(self, job_id: str, **updates: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            for key, value in updates.items():
                setattr(job, key, value)

    def submit_upload_job(
        self,
        *,
        user_id: str,
        user_role: str,
        target_chat_id: str,
        target_chat_title: str,
        file_payloads: List[tuple[str, bytes]],
        chunk_size: int,
        chunk_overlap: int,
        llm_model: str,
        embedding_model: str,
        api_key: str,
        repo: Any,
        upsert_fn: Callable[..., int],
        delete_fn: Optional[Callable[[str, str], None]] = None,
    ) -> BackgroundUploadJob:
        """Start a daemon thread ingesting PDFs for target_chat_id."""
        job_id = str(uuid.uuid4())
        job = BackgroundUploadJob(
            job_id=job_id,
            user_id=user_id,
            target_chat_id=target_chat_id,
            target_chat_title=target_chat_title or "Chat",
            file_names=[name for name, _ in file_payloads],
            status="running",
            stage="Starting upload...",
            progress=0.02,
        )
        with self._lock:
            self._jobs[job_id] = job

        def _worker() -> None:
            created_doc_ids: List[str] = []
            attached_doc_ids: List[str] = []

            def _is_cancelled() -> bool:
                return job.cancel_event.is_set()

            def _ensure_not_cancelled() -> None:
                if _is_cancelled():
                    raise IngestionCancelledError("Upload cancelled.")

            def _rollback() -> None:
                for doc_id in attached_doc_ids:
                    try:
                        repo.detach_document_from_chat(target_chat_id, doc_id, user_id)
                    except Exception:
                        pass
                for doc_id in created_doc_ids:
                    try:
                        repo.delete_user_document(user_id, doc_id)
                    except Exception:
                        pass
                    if delete_fn is not None:
                        try:
                            delete_fn(user_id, doc_id)
                        except Exception:
                            pass

            try:
                records: List[dict[str, Any]] = []
                total_files = max(1, len(file_payloads))
                total_pages = 0

                for f_idx, (file_name, pdf_bytes) in enumerate(file_payloads, start=1):
                    _ensure_not_cancelled()
                    if not pdf_bytes:
                        raise ValueError(f"Uploaded file '{file_name}' is empty.")

                    self._update_job(
                        job_id,
                        stage=f"Parsing {file_name} ({f_idx}/{total_files})",
                        progress=0.05 + 0.25 * ((f_idx - 1) / total_files),
                    )
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                        tmp_file.write(pdf_bytes)
                        tmp_path = tmp_file.name

                    try:
                        clean_name = sanitize_text(file_name)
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
                            raise ValueError(f"PDF '{clean_name}' contains no extractable text.")
                        _ensure_not_cancelled()
                        self._update_job(
                            job_id,
                            stage=f"Summarizing {clean_name} ({f_idx}/{total_files})",
                            progress=0.18 + 0.22 * ((f_idx - 1) / total_files),
                        )
                        file_hash = hashlib.sha256(pdf_bytes).hexdigest()
                        _, summary_doc = generate_broad_summary_file(
                            chunks=file_chunks,
                            file_name=clean_name,
                            file_hash=file_hash,
                            model_name=llm_model,
                            api_key=api_key,
                        )
                        records.append(
                            {
                                "file_name": clean_name,
                                "pdf_bytes": pdf_bytes,
                                "page_count": len(docs),
                                "chunks": [summary_doc] + file_chunks,
                            }
                        )
                        total_pages += len(docs)
                    finally:
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass

                total_chunks = sum(len(r["chunks"]) for r in records)
                processed_chunks_before_file = 0

                for f_idx, rec in enumerate(records, start=1):
                    _ensure_not_cancelled()
                    self._update_job(
                        job_id,
                        stage=f"Uploading {rec['file_name']} to storage",
                        progress=0.42 + 0.08 * ((f_idx - 1) / total_files),
                    )
                    doc_row = repo.upload_pdf_document(
                        user_id=user_id,
                        file_name=rec["file_name"],
                        pdf_bytes=rec["pdf_bytes"],
                        role=user_role,
                        page_count=rec["page_count"],
                        chunk_count=len(rec["chunks"]),
                        embedding_model=embedding_model,
                    )
                    if not doc_row.get("deduplicated"):
                        created_doc_ids.append(doc_row["id"])
                        self._update_job(
                            job_id,
                            stage=f"Embedding & indexing {rec['file_name']} ({f_idx}/{total_files})",
                            progress=0.50 + 0.45 * (processed_chunks_before_file / max(1, total_chunks)),
                        )

                        def _on_batch(done_in_file: int, _file_total: int) -> None:
                            overall = (processed_chunks_before_file + done_in_file) / max(1, total_chunks)
                            self._update_job(
                                job_id,
                                stage=f"Embedding {rec['file_name']} ({done_in_file}/{len(rec['chunks'])} chunks)",
                                progress=min(0.95, 0.50 + 0.45 * overall),
                            )

                        upsert_fn(
                            rec["chunks"],
                            user_id,
                            doc_row["id"],
                            rec["file_name"],
                            _is_cancelled,
                            _on_batch,
                        )
                    processed_chunks_before_file += len(rec["chunks"])

                    _ensure_not_cancelled()
                    repo.attach_document_to_chat(target_chat_id, doc_row["id"], user_id)
                    attached_doc_ids.append(doc_row["id"])

                self._update_job(
                    job_id,
                    status="completed",
                    stage="Completed",
                    progress=1.0,
                    total_pages=total_pages,
                    total_chunks=total_chunks,
                    created_doc_ids=list(created_doc_ids),
                    attached_doc_ids=list(attached_doc_ids),
                )
            except IngestionCancelledError:
                _rollback()
                self._update_job(
                    job_id,
                    status="cancelled",
                    stage="Cancelled",
                    progress=0.0,
                    created_doc_ids=[],
                    attached_doc_ids=[],
                )
            except Exception as exc:
                _rollback()
                self._update_job(
                    job_id,
                    status="failed",
                    stage="Failed",
                    error=str(exc),
                    created_doc_ids=[],
                    attached_doc_ids=[],
                )

        thread = threading.Thread(
            target=_worker,
            name=f"vidya-upload-{job_id[:8]}",
            daemon=True,
        )
        with self._lock:
            self._threads[job_id] = thread
        thread.start()
        return job

    def list_user_jobs(self, user_id: str) -> List[dict[str, Any]]:
        with self._lock:
            return [job.snapshot() for job in self._jobs.values() if job.user_id == user_id]

    def has_running_jobs(self, user_id: str) -> bool:
        with self._lock:
            return any(
                job.user_id == user_id and job.status == "running"
                for job in self._jobs.values()
            )

    def cancel_job(self, job_id: str, user_id: Optional[str] = None) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            if user_id is not None and job.user_id != user_id:
                return False
            job.cancel_event.set()
            if job.status == "running":
                job.stage = "Cancelling..."
            return True

    def cancel_user_jobs(self, user_id: str, wait_timeout: float = 1.5) -> int:
        """Cancel all running jobs for user_id (called on Sign Out) and clear non-running alerts."""
        threads_to_wait: List[threading.Thread] = []
        cancelled = 0
        with self._lock:
            for job_id, job in list(self._jobs.items()):
                if job.user_id != user_id:
                    continue
                if job.status == "running":
                    job.cancel_event.set()
                    job.stage = "Cancelling on sign-out..."
                    cancelled += 1
                    th = self._threads.get(job_id)
                    if th is not None and th.is_alive():
                        threads_to_wait.append(th)
                else:
                    self._jobs.pop(job_id, None)
                    self._threads.pop(job_id, None)

        per_wait = max(0.2, wait_timeout / max(1, len(threads_to_wait)))
        for th in threads_to_wait:
            th.join(timeout=per_wait)
        return cancelled

    def mark_job_synced(self, job_id: str) -> None:
        self._update_job(job_id, synced_in_ui=True)

    def dismiss_job(self, job_id: str, user_id: Optional[str] = None) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            if user_id is not None and job.user_id != user_id:
                return
            if job.status != "running":
                self._jobs.pop(job_id, None)
                self._threads.pop(job_id, None)
