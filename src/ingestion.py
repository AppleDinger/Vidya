"""
Ingestion & Vector Storage Pipeline for Vidya.

Handles PDF loading, token-aware document chunking using RecursiveCharacterTextSplitter,
embedding generation with Google Gemini text-embedding-004, and persistent ChromaDB indexing.
"""

import os
import shutil
import time
from pathlib import Path
from typing import List, Optional

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma

from src.config import (
    AVAILABLE_EMBEDDING_MODELS,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_EMBEDDING_MODEL,
    CHROMA_DIR,
    get_active_api_key,
)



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

    # Normalize metadata:
    # 1. Provide 1-indexed page numbering for intuitive citations (PyPDF uses 0-indexed).
    # 2. Extract clean file basename rather than full absolute path.
    for doc in raw_docs:
        page_num = doc.metadata.get("page", 0)
        doc.metadata["page"] = page_num + 1  # 1-indexed for human readability
        doc.metadata["file_name"] = path_obj.name
        doc.metadata["source"] = path_obj.name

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

    chunks = splitter.split_documents(documents)

    # Enrich metadata with chunk identifiers for transparent inspectability in UI
    for idx, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = idx + 1
        chunk.metadata["total_chunks"] = len(chunks)

    return chunks


class _ResilientGoogleEmbeddings(GoogleGenerativeAIEmbeddings):
    """Adds transient 500/429 retry with exponential backoff around embed_query."""

    def embed_query(self, text: str, *args, **kwargs) -> List[float]:
        clean_text = text.strip() if isinstance(text, str) else str(text)
        for attempt in range(3):
            try:
                if attempt == 0:
                    return super().embed_query(clean_text, *args, **kwargs)
                fresh = GoogleGenerativeAIEmbeddings(
                    model=self.model,
                    google_api_key=self.google_api_key,
                )
                return fresh.embed_query(clean_text, *args, **kwargs)
            except Exception as exc:
                err_msg = str(exc)
                is_transient = any(
                    token in err_msg for token in ("500", "429", "INTERNAL", "RESOURCE_EXHAUSTED")
                )
                if is_transient and attempt < 2:
                    time.sleep(2 ** (attempt + 1))
                else:
                    raise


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
        model=model_name or DEFAULT_EMBEDDING_MODEL,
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
            for start in range(0, len(chunks), batch_size):
                batch = chunks[start : start + batch_size]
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
                            time.sleep(62)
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
