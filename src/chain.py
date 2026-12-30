"""
Conversational Retrieval & Grounded Prompting Chain for Vidya.

Implements:
1. History-aware query reformulation for follow-up conversational turns.
2. Strict hallucination-resistant system prompting.
3. Direct source citation enforcement (document name + page numbers).
4. End-to-end LCEL retrieval chain returning both final answers and retrieved context documents.
"""

import logging
import re
from typing import Any, Callable, List, Optional
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_community.retrievers import BM25Retriever
from langchain_community.document_compressors.flashrank_rerank import FlashrankRerank
try:
    from langchain.chains import create_history_aware_retriever, create_retrieval_chain
    from langchain.chains.combine_documents import create_stuff_documents_chain
    from langchain.retrievers import EnsembleRetriever, ContextualCompressionRetriever
except (ImportError, ModuleNotFoundError):
    from langchain_classic.chains import (
        create_history_aware_retriever,
        create_retrieval_chain,
    )
    from langchain_classic.chains.combine_documents import (
        create_stuff_documents_chain,
    )
    from langchain_classic.retrievers import (
        EnsembleRetriever,
        ContextualCompressionRetriever,
    )
from langchain_chroma import Chroma
from langchain_qdrant import QdrantVectorStore
from pydantic import Field
from qdrant_client import QdrantClient, models

from src.config import (
    DEFAULT_LLM_MODEL,
    DEFAULT_TEMPERATURE,
    DEFAULT_RETRIEVAL_K,
    DEFAULT_HYBRID_CANDIDATES_K,
    DEFAULT_DENSE_WEIGHT,
    DEFAULT_SPARSE_WEIGHT,
    DEFAULT_RERANKER_MODEL,
    QDRANT_COLLECTION_NAME,
    get_active_api_key,
)
from src.ingestion import extract_text_content, format_pgvector_literal, get_all_documents_from_vectorstore



# ==============================================================================
# Prompt Engineering & Grounding Safeguards
# ==============================================================================

# Prompt 1: Contextualize Question (Query Rewriting for Multi-turn Continuity)
CONTEXTUALIZE_Q_SYSTEM_PROMPT = """Given a chat history and the latest user question \
which might reference context in the chat history, formulate a standalone question \
which can be understood without the chat history. Do NOT answer the question, \
just reformulate it if needed and otherwise return it as is."""

CONTEXTUALIZE_Q_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", CONTEXTUALIZE_Q_SYSTEM_PROMPT),
        MessagesPlaceholder("chat_history"),
        ("human", "{input}"),
    ]
)

# Prompt 2: Grounded Answering & Strict Anti-Hallucination Guardrails
QA_SYSTEM_PROMPT = """You are Vidya, an enterprise-grade Document Intelligence and Research Assistant.
Your highest imperative is absolute factual grounding and zero hallucination.

Operating Rules:
1. Grounding: Answer the question using ONLY the provided retrieved context below. Do not assume, extrapolate, or use pre-trained external knowledge not present in the context.
2. Intent & Phrasing Flexibility: Interpret the user's question generously—if the user asks general/basic questions ("what is this document about", "summarize", "title", "author", "main points") or uses casual wording, synonyms, abbreviations, or slightly imprecise phrasing, synthesize a helpful answer from the retrieved excerpts and overview chunks. Only use the fallback when the retrieved context genuinely lacks relevant information.
3. Missing Information: If the context does not contain sufficient information to answer the question, state:
   "I cannot find this information in the uploaded document(s)."
   Do not guess, apologize profusely, or fabricate plausible answers.
4. Citations: For every major claim, bullet point, or fact you provide, include an inline citation to the source document and page number in the format: [Page X] or [File: filename, Page X].
5. Tone & Clarity: Maintain a structured, professional, and analytical tone. Use markdown headings and bullet points where appropriate for readability.

Retrieved Context:
{context}"""

QA_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", QA_SYSTEM_PROMPT),
        MessagesPlaceholder("chat_history"),
        ("human", "{input}"),
    ]
)


def get_llm(
    model_name: str = DEFAULT_LLM_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
    api_key: Optional[str] = None,
) -> ChatGoogleGenerativeAI:
    """
    Initializes the Google Gemini LLM instance (e.g. gemini-2.5-flash or gemini-2.5-pro).

    Temperature is strictly set to 0.0 to eliminate stochastic variance
    and enforce deterministic, grounded factual retrieval.
    """
    active_api_key = api_key or get_active_api_key()
    if not active_api_key:
        raise ValueError("Gemini/Google API key must be provided or configured in .env")

    return ChatGoogleGenerativeAI(
        model=model_name,
        temperature=temperature,
        google_api_key=active_api_key,
    )


def generate_chat_title(
    first_prompt: str,
    model_name: str = DEFAULT_LLM_MODEL,
    api_key: Optional[str] = None,
) -> str:
    """
    Generate a concise 3-6 word chat title from the user's first prompt.

    Uses Gemini at temperature=0.0 when an API key is configured, falling back
    to a deterministic keyword/prefix summary when offline or rate-limited.
    """
    cleaned = " ".join((first_prompt or "").strip().split())
    if not cleaned:
        return "New Chat"

    words = cleaned.split()
    fallback_title = " ".join(words[:6]).rstrip("?!.,;:")
    if len(words) > 6:
        fallback_title = f"{fallback_title}..."
    fallback_title = fallback_title[:48] or "New Chat"

    resolved_key = (api_key or get_active_api_key() or "").strip()
    if not resolved_key or resolved_key.startswith("your_"):
        return fallback_title

    try:
        llm = get_llm(model_name=model_name, temperature=0.0, api_key=resolved_key)
        resp = llm.invoke(
            [
                (
                    "system",
                    "Summarize the user's prompt into a concise 3 to 6 word chat title. "
                    "Return ONLY the title text without quotes, markdown, or trailing punctuation.",
                ),
                ("human", cleaned[:400]),
            ]
        )
        raw_title = extract_text_content(getattr(resp, "content", resp)).strip('"\'`')
        title_line = " ".join(raw_title.splitlines()[0].split()) if raw_title else ""
        if 2 <= len(title_line) <= 60:
            return title_line
    except Exception:
        pass
    return fallback_title


def build_hybrid_retriever(
    vectorstore: Chroma,
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    use_hybrid: bool = True,
    use_reranker: bool = True,
    dense_weight: float = DEFAULT_DENSE_WEIGHT,
    sparse_weight: float = DEFAULT_SPARSE_WEIGHT,
    candidate_k: int = DEFAULT_HYBRID_CANDIDATES_K,
    reranker_model: str = DEFAULT_RERANKER_MODEL,
    documents: Optional[List[Document]] = None,
) -> BaseRetriever:
    """
    Constructs a two-stage Hybrid Retriever (Dense Chroma + Sparse BM25 via RRF)
    optionally followed by FlashRank cross-encoder reranking.

    Args:
        vectorstore: Active Chroma vectorstore instance.
        retrieval_k: Final number of top chunks returned to the LLM/caller.
        use_hybrid: Whether to fuse dense semantic search with BM25 lexical search via RRF.
        use_reranker: Whether to apply FlashRank cross-encoder reranking.
        dense_weight: RRF weight for dense vector similarity results.
        sparse_weight: RRF weight for BM25 lexical results.
        candidate_k: Candidate pool size fetched from each retriever before fusion/reranking.
        reranker_model: FlashRank ONNX cross-encoder model name.
        documents: Optional pre-loaded documents for BM25 (fetched from Chroma if omitted).

    Returns:
        Configured LangChain BaseRetriever.
    """
    fetch_k = max(candidate_k, retrieval_k) if use_reranker else retrieval_k
    dense_retriever = vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": fetch_k},
    )

    base_retriever: BaseRetriever = dense_retriever
    if use_hybrid:
        corpus_docs = documents if documents is not None else get_all_documents_from_vectorstore(vectorstore)
        if corpus_docs:
            bm25_retriever = BM25Retriever.from_documents(corpus_docs, k=fetch_k)
            base_retriever = EnsembleRetriever(
                retrievers=[dense_retriever, bm25_retriever],
                weights=[dense_weight, sparse_weight],
            )

    if use_reranker:
        return _ResilientRerankRetriever(
            base_retriever=base_retriever,
            reranker_model=reranker_model,
            top_n=retrieval_k,
        )

    return base_retriever


def build_qdrant_scope_filter(user_id: str, document_ids: List[str]) -> models.Filter:
    """Build mandatory Qdrant must-filter scoping both metadata.user_id and metadata.document_id."""
    clean_user = (user_id or "").strip()
    if not clean_user:
        raise ValueError("user_id is required for Qdrant scope filtering.")

    clean_docs = [str(doc_id).strip() for doc_id in (document_ids or []) if str(doc_id).strip()]
    if not clean_docs:
        raise ValueError("document_ids must be non-empty for Qdrant scope filtering.")

    return models.Filter(
        must=[
            models.FieldCondition(
                key="metadata.user_id",
                match=models.MatchValue(value=clean_user),
            ),
            models.FieldCondition(
                key="metadata.document_id",
                match=models.MatchAny(any=clean_docs),
            ),
        ]
    )


def scroll_scoped_qdrant_documents(
    client: QdrantClient,
    user_id: str,
    document_ids: List[str],
    collection_name: str = QDRANT_COLLECTION_NAME,
    batch_size: int = 256,
) -> List[Document]:
    """Fetch only chunks matching (user_id, document_ids) via client.scroll for BM25."""
    clean_docs = [str(doc_id).strip() for doc_id in (document_ids or []) if str(doc_id).strip()]
    if not clean_docs:
        return []

    scope_filter = build_qdrant_scope_filter(user_id, clean_docs)
    if not client.collection_exists(collection_name):
        return []

    docs: List[Document] = []
    offset = None
    while True:
        points, next_offset = client.scroll(
            collection_name=collection_name,
            scroll_filter=scope_filter,
            with_payload=True,
            with_vectors=False,
            limit=batch_size,
            offset=offset,
        )
        for point in points:
            payload = point.payload or {}
            text = payload.get("page_content")
            if text is None:
                continue
            meta = dict(payload.get("metadata") or {})
            docs.append(Document(page_content=text, metadata=meta))
        if next_offset is None:
            break
        offset = next_offset

    docs.sort(
        key=lambda d: (
            str(d.metadata.get("document_id", "")),
            int(d.metadata.get("chunk_index", 0) or 0),
        )
    )
    return docs


_BROAD_SUMMARY_RE = re.compile(
    r"\b("
    r"summari[sz]e|summary|overview|tl;?dr|takeaways?|main\s+(?:idea|points?|findings?|contributions?|topics?)|"
    r"key\s+(?:points?|findings?|takeaways?|highlights?|concepts?)|"
    r"what\s+(?:is|are)\s+(?:this|the)\s+(?:paper|document|doc|pdf|article|report|file)|"
    r"about\s+(?:this|the)\s+(?:paper|document|doc|pdf|article|report|file)|"
    r"explain\s+(?:this|the)\s+(?:paper|document|doc|pdf|article|report|file)|"
    r"tell\s+me\s+about|brief\s+me|title|authors?|topic|subject|contents?|"
    r"gist|abstract|high[\s-]?level|describe"
    r")\b",
    re.IGNORECASE,
)


def is_broad_summary_query(query: str) -> bool:
    """Return True when a user prompt asks for a broad document summary or overview."""
    return bool(_BROAD_SUMMARY_RE.search(query or ""))


class _SummaryAwareRetriever(BaseRetriever):
    """Prioritize indexed broad_summary chunks when the query asks for a document overview."""

    inner_retriever: BaseRetriever
    corpus_loader: Optional[Callable[[], List[Document]]] = Field(default=None, exclude=True)

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: Optional[CallbackManagerForRetrieverRun] = None,
    ) -> List[Document]:
        if not is_broad_summary_query(query):
            return self.inner_retriever.invoke(query)

        summary_docs: List[Document] = []
        if self.corpus_loader is not None:
            try:
                all_docs = self.corpus_loader() or []
                summary_docs = [
                    d for d in all_docs
                    if (d.metadata or {}).get("doc_type") == "broad_summary"
                ]
            except Exception:
                summary_docs = []

        retrieved = self.inner_retriever.invoke(query)
        if not summary_docs:
            return retrieved

        seen = {
            (
                str((d.metadata or {}).get("document_id", "")),
                int((d.metadata or {}).get("chunk_index", 0) or 0),
                d.page_content,
            )
            for d in summary_docs
        }
        merged = list(summary_docs)
        for doc in retrieved:
            meta = doc.metadata or {}
            key = (
                str(meta.get("document_id", "")),
                int(meta.get("chunk_index", 0) or 0),
                doc.page_content,
            )
            if key not in seen:
                seen.add(key)
                merged.append(doc)
        return merged


class _EmptyScopeRetriever(BaseRetriever):
    """Short-circuit retriever returning [] when active_doc_ids is empty."""

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: Optional[CallbackManagerForRetrieverRun] = None,
    ) -> List[Document]:
        return []


class _DeterministicTieBreakRetriever(BaseRetriever):
    """Wraps a retriever and breaks score ties deterministically by chunk_index."""

    inner_retriever: BaseRetriever
    top_k: Optional[int] = Field(default=None)

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: Optional[CallbackManagerForRetrieverRun] = None,
    ) -> List[Document]:
        docs = self.inner_retriever.invoke(query)
        if not docs:
            return []

        has_scores = any("relevance_score" in (doc.metadata or {}) for doc in docs)
        if has_scores:
            docs = sorted(
                docs,
                key=lambda d: (
                    -round(float((d.metadata or {}).get("relevance_score", 0.0)), 9),
                    int((d.metadata or {}).get("chunk_index", 0) or 0),
                    str((d.metadata or {}).get("document_id", "")),
                ),
            )
        else:
            seen: set[tuple[str, int, str]] = set()
            deduped: List[Document] = []
            for doc in docs:
                meta = doc.metadata or {}
                key = (
                    str(meta.get("document_id", "")),
                    int(meta.get("chunk_index", 0) or 0),
                    doc.page_content,
                )
                if key not in seen:
                    seen.add(key)
                    deduped.append(doc)
            docs = deduped

        if self.top_k is not None and self.top_k > 0:
            return docs[: self.top_k]
        return docs


_FLASHRANK_CACHE: dict[tuple[str, int], Any] = {}


def _get_flashrank_compressor(reranker_model: str, top_n: int):
    """Lazily initialize and cache a healthy FlashrankRerank compressor."""
    key = (reranker_model, int(top_n))
    cached = _FLASHRANK_CACHE.get(key)
    if cached is not None:
        return cached
    compressor = FlashrankRerank(model=reranker_model, top_n=top_n)
    _FLASHRANK_CACHE[key] = compressor
    return compressor


class _ResilientRerankRetriever(BaseRetriever):
    """Apply FlashRank cross-encoder reranking with automatic fallback on runtime errors."""

    base_retriever: BaseRetriever
    reranker_model: str = Field(default=DEFAULT_RERANKER_MODEL)
    top_n: int = Field(default=DEFAULT_RETRIEVAL_K)

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: Optional[CallbackManagerForRetrieverRun] = None,
    ) -> List[Document]:
        docs = self.base_retriever.invoke(query)
        if not docs:
            return []
        try:
            compressor = _get_flashrank_compressor(self.reranker_model, self.top_n)
            reranked = list(compressor.compress_documents(docs, query))
            return reranked or docs[: self.top_n]
        except Exception as exc:
            _FLASHRANK_CACHE.pop((self.reranker_model, int(self.top_n)), None)
            logging.getLogger(__name__).warning(
                "FlashRank reranker unavailable (%s); falling back to Hybrid RRF order.",
                exc,
            )
            return docs[: self.top_n]


def _assemble_scoped_hybrid_retriever(
    dense_retriever: BaseRetriever,
    corpus_loader: Callable[[], List[Document]],
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    use_hybrid: bool = True,
    use_reranker: bool = True,
    dense_weight: float = DEFAULT_DENSE_WEIGHT,
    sparse_weight: float = DEFAULT_SPARSE_WEIGHT,
    candidate_k: int = DEFAULT_HYBRID_CANDIDATES_K,
    reranker_model: str = DEFAULT_RERANKER_MODEL,
) -> BaseRetriever:
    """Assemble scoped dense + optional BM25 + resilient FlashRank + deterministic tie-break."""
    fetch_k = max(candidate_k, retrieval_k) if use_reranker else retrieval_k
    base_retriever: BaseRetriever = dense_retriever
    if use_hybrid:
        corpus_docs = corpus_loader()
        if not corpus_docs:
            return _EmptyScopeRetriever()
        bm25_retriever = BM25Retriever.from_documents(corpus_docs, k=fetch_k)
        base_retriever = EnsembleRetriever(
            retrievers=[dense_retriever, bm25_retriever],
            weights=[dense_weight, sparse_weight],
        )

    if use_reranker:
        reranked = _ResilientRerankRetriever(
            base_retriever=base_retriever,
            reranker_model=reranker_model,
            top_n=retrieval_k,
        )
        return _DeterministicTieBreakRetriever(inner_retriever=reranked, top_k=retrieval_k)

    return _DeterministicTieBreakRetriever(inner_retriever=base_retriever, top_k=retrieval_k)


class _PgvectorDenseRetriever(BaseRetriever):
    """Scoped dense similarity retriever backed by Supabase pgvector RPC."""

    client: Any = Field(exclude=True)
    embeddings: Any = Field(exclude=True)
    user_id: str
    document_ids: List[str]
    k: int = Field(default=DEFAULT_HYBRID_CANDIDATES_K)

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: Optional[CallbackManagerForRetrieverRun] = None,
    ) -> List[Document]:
        if not self.user_id or not self.document_ids:
            return []
        query_vec = self.embeddings.embed_query(query)
        resp = self.client.rpc(
            "match_document_chunks",
            {
                "query_embedding": format_pgvector_literal(query_vec),
                "filter_user_id": self.user_id,
                "filter_document_ids": self.document_ids,
                "match_count": self.k,
            },
        ).execute()
        docs: List[Document] = []
        for row in getattr(resp, "data", None) or []:
            content = row.get("content")
            if content is None:
                continue
            meta = dict(row.get("metadata") or {})
            meta.setdefault("user_id", self.user_id)
            if row.get("document_id") is not None:
                meta.setdefault("document_id", str(row["document_id"]))
            if row.get("chunk_index") is not None:
                meta.setdefault("chunk_index", row["chunk_index"])
            docs.append(Document(page_content=content, metadata=meta))
        return docs


def scroll_scoped_pgvector_documents(
    client: Any,
    user_id: str,
    document_ids: List[str],
    batch_size: int = 500,
) -> List[Document]:
    """Fetch only chunks matching (user_id, document_ids) from Supabase document_chunks."""
    clean_user = (user_id or "").strip()
    if not clean_user:
        raise ValueError("user_id is required for pgvector scope filtering.")
    clean_docs = [str(doc_id).strip() for doc_id in (document_ids or []) if str(doc_id).strip()]
    if not clean_docs:
        return []

    docs: List[Document] = []
    offset = 0
    while True:
        resp = (
            client.table("document_chunks")
            .select("document_id, chunk_index, content, metadata")
            .eq("user_id", clean_user)
            .in_("document_id", clean_docs)
            .order("document_id")
            .order("chunk_index")
            .range(offset, offset + batch_size - 1)
            .execute()
        )
        rows = getattr(resp, "data", None) or []
        for row in rows:
            content = row.get("content")
            if content is None:
                continue
            meta = dict(row.get("metadata") or {})
            meta.setdefault("user_id", clean_user)
            if row.get("document_id") is not None:
                meta.setdefault("document_id", str(row["document_id"]))
            if row.get("chunk_index") is not None:
                meta.setdefault("chunk_index", row["chunk_index"])
            docs.append(Document(page_content=content, metadata=meta))
        if len(rows) < batch_size:
            break
        offset += batch_size

    docs.sort(
        key=lambda d: (
            str(d.metadata.get("document_id", "")),
            int(d.metadata.get("chunk_index", 0) or 0),
        )
    )
    return docs


def build_scoped_pgvector_retriever(
    client: Any,
    embeddings: Any,
    user_id: str,
    document_ids: List[str],
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    use_hybrid: bool = True,
    use_reranker: bool = True,
    dense_weight: float = DEFAULT_DENSE_WEIGHT,
    sparse_weight: float = DEFAULT_SPARSE_WEIGHT,
    candidate_k: int = DEFAULT_HYBRID_CANDIDATES_K,
    reranker_model: str = DEFAULT_RERANKER_MODEL,
) -> BaseRetriever:
    """Construct a mandatory user_id + document_id scoped Supabase pgvector hybrid retriever."""
    clean_user = (user_id or "").strip()
    if not clean_user:
        raise ValueError("user_id is required for pgvector retrieval.")

    clean_docs = [str(doc_id).strip() for doc_id in (document_ids or []) if str(doc_id).strip()]
    if not clean_docs:
        return _EmptyScopeRetriever()

    fetch_k = max(candidate_k, retrieval_k) if use_reranker else retrieval_k
    dense_retriever = _PgvectorDenseRetriever(
        client=client,
        embeddings=embeddings,
        user_id=clean_user,
        document_ids=clean_docs,
        k=fetch_k,
    )
    return _assemble_scoped_hybrid_retriever(
        dense_retriever=dense_retriever,
        corpus_loader=lambda: scroll_scoped_pgvector_documents(
            client=client,
            user_id=clean_user,
            document_ids=clean_docs,
        ),
        retrieval_k=retrieval_k,
        use_hybrid=use_hybrid,
        use_reranker=use_reranker,
        dense_weight=dense_weight,
        sparse_weight=sparse_weight,
        candidate_k=candidate_k,
        reranker_model=reranker_model,
    )


def retrieve_scoped_pgvector_chunks(
    client: Any,
    embeddings: Any,
    user_id: str,
    document_ids: List[str],
    query: str,
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    use_hybrid: bool = True,
    use_reranker: bool = True,
    dense_weight: float = DEFAULT_DENSE_WEIGHT,
    sparse_weight: float = DEFAULT_SPARSE_WEIGHT,
    candidate_k: int = DEFAULT_HYBRID_CANDIDATES_K,
    reranker_model: str = DEFAULT_RERANKER_MODEL,
) -> List[Document]:
    """Execute scoped Supabase pgvector retrieval, returning [] when document_ids is empty."""
    clean_docs = [str(doc_id).strip() for doc_id in (document_ids or []) if str(doc_id).strip()]
    if not clean_docs:
        return []
    retriever = build_scoped_pgvector_retriever(
        client=client,
        embeddings=embeddings,
        user_id=user_id,
        document_ids=clean_docs,
        retrieval_k=retrieval_k,
        use_hybrid=use_hybrid,
        use_reranker=use_reranker,
        dense_weight=dense_weight,
        sparse_weight=sparse_weight,
        candidate_k=candidate_k,
        reranker_model=reranker_model,
    )
    return retriever.invoke(query)


def build_scoped_qdrant_retriever(
    client: QdrantClient,
    embeddings,
    user_id: str,
    document_ids: List[str],
    collection_name: str = QDRANT_COLLECTION_NAME,
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    use_hybrid: bool = True,
    use_reranker: bool = True,
    dense_weight: float = DEFAULT_DENSE_WEIGHT,
    sparse_weight: float = DEFAULT_SPARSE_WEIGHT,
    candidate_k: int = DEFAULT_HYBRID_CANDIDATES_K,
    reranker_model: str = DEFAULT_RERANKER_MODEL,
) -> BaseRetriever:
    """Construct a mandatory user_id + document_id scoped Qdrant hybrid retriever."""
    clean_user = (user_id or "").strip()
    if not clean_user:
        raise ValueError("user_id is required for Qdrant retrieval.")

    clean_docs = [str(doc_id).strip() for doc_id in (document_ids or []) if str(doc_id).strip()]
    if not clean_docs:
        return _EmptyScopeRetriever()

    scope_filter = build_qdrant_scope_filter(clean_user, clean_docs)
    fetch_k = max(candidate_k, retrieval_k) if use_reranker else retrieval_k

    qdrant_store = QdrantVectorStore(
        client=client,
        collection_name=collection_name,
        embedding=embeddings,
    )
    dense_retriever = qdrant_store.as_retriever(
        search_type="similarity",
        search_kwargs={"k": fetch_k, "filter": scope_filter},
    )
    return _assemble_scoped_hybrid_retriever(
        dense_retriever=dense_retriever,
        corpus_loader=lambda: scroll_scoped_qdrant_documents(
            client=client,
            user_id=clean_user,
            document_ids=clean_docs,
            collection_name=collection_name,
        ),
        retrieval_k=retrieval_k,
        use_hybrid=use_hybrid,
        use_reranker=use_reranker,
        dense_weight=dense_weight,
        sparse_weight=sparse_weight,
        candidate_k=candidate_k,
        reranker_model=reranker_model,
    )


def retrieve_scoped_qdrant_chunks(
    client: QdrantClient,
    embeddings,
    user_id: str,
    document_ids: List[str],
    query: str,
    collection_name: str = QDRANT_COLLECTION_NAME,
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    use_hybrid: bool = True,
    use_reranker: bool = True,
    dense_weight: float = DEFAULT_DENSE_WEIGHT,
    sparse_weight: float = DEFAULT_SPARSE_WEIGHT,
    candidate_k: int = DEFAULT_HYBRID_CANDIDATES_K,
    reranker_model: str = DEFAULT_RERANKER_MODEL,
) -> List[Document]:
    """Execute scoped Qdrant retrieval, short-circuiting immediately when document_ids is empty."""
    clean_docs = [str(doc_id).strip() for doc_id in (document_ids or []) if str(doc_id).strip()]
    if not clean_docs:
        return []
    retriever = build_scoped_qdrant_retriever(
        client=client,
        embeddings=embeddings,
        user_id=user_id,
        document_ids=clean_docs,
        collection_name=collection_name,
        retrieval_k=retrieval_k,
        use_hybrid=use_hybrid,
        use_reranker=use_reranker,
        dense_weight=dense_weight,
        sparse_weight=sparse_weight,
        candidate_k=candidate_k,
        reranker_model=reranker_model,
    )
    return retriever.invoke(query)


def build_rag_chain(
    vectorstore: Optional[Chroma] = None,
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    model_name: str = DEFAULT_LLM_MODEL,
    api_key: Optional[str] = None,
    use_hybrid: bool = True,
    use_reranker: bool = True,
    dense_weight: float = DEFAULT_DENSE_WEIGHT,
    sparse_weight: float = DEFAULT_SPARSE_WEIGHT,
    candidate_k: int = DEFAULT_HYBRID_CANDIDATES_K,
    qdrant_client: Optional[QdrantClient] = None,
    pgvector_client: Any = None,
    embeddings=None,
    user_id: Optional[str] = None,
    document_ids: Optional[List[str]] = None,
    collection_name: str = QDRANT_COLLECTION_NAME,
):
    """
    Constructs a production-grade conversational retrieval chain.

    Supports ChromaDB (MCP / RAGAS eval), Qdrant, and Supabase pgvector
    for user_id + document_id-scoped multi-chat retrieval.

    Returns:
        A LangChain Runnable returning a dict with keys:
        - "answer": The LLM generated response
        - "context": List of retrieved Document chunks with metadata
    """
    llm = get_llm(model_name=model_name, api_key=api_key)

    if pgvector_client is not None and user_id is not None:
        clean_doc_ids = list(document_ids or [])
        base_retriever = build_scoped_pgvector_retriever(
            client=pgvector_client,
            embeddings=embeddings,
            user_id=user_id,
            document_ids=clean_doc_ids,
            retrieval_k=retrieval_k,
            use_hybrid=use_hybrid,
            use_reranker=use_reranker,
            dense_weight=dense_weight,
            sparse_weight=sparse_weight,
            candidate_k=candidate_k,
        )
        retriever: BaseRetriever = (
            _SummaryAwareRetriever(
                inner_retriever=base_retriever,
                corpus_loader=lambda: scroll_scoped_pgvector_documents(
                    client=pgvector_client,
                    user_id=user_id,
                    document_ids=clean_doc_ids,
                ),
            )
            if clean_doc_ids
            else base_retriever
        )
    elif qdrant_client is not None and user_id is not None:
        clean_doc_ids = list(document_ids or [])
        base_retriever = build_scoped_qdrant_retriever(
            client=qdrant_client,
            embeddings=embeddings,
            user_id=user_id,
            document_ids=clean_doc_ids,
            collection_name=collection_name,
            retrieval_k=retrieval_k,
            use_hybrid=use_hybrid,
            use_reranker=use_reranker,
            dense_weight=dense_weight,
            sparse_weight=sparse_weight,
            candidate_k=candidate_k,
        )
        retriever = (
            _SummaryAwareRetriever(
                inner_retriever=base_retriever,
                corpus_loader=lambda: scroll_scoped_qdrant_documents(
                    client=qdrant_client,
                    user_id=user_id,
                    document_ids=clean_doc_ids,
                    collection_name=collection_name,
                ),
            )
            if clean_doc_ids
            else base_retriever
        )
    else:
        if vectorstore is None:
            raise ValueError(
                "Either vectorstore (Chroma), (pgvector_client, user_id), or (qdrant_client, user_id) must be provided."
            )
        base_retriever = build_hybrid_retriever(
            vectorstore=vectorstore,
            retrieval_k=retrieval_k,
            use_hybrid=use_hybrid,
            use_reranker=use_reranker,
            dense_weight=dense_weight,
            sparse_weight=sparse_weight,
            candidate_k=candidate_k,
        )
        retriever = _SummaryAwareRetriever(
            inner_retriever=base_retriever,
            corpus_loader=lambda: get_all_documents_from_vectorstore(vectorstore),
        )

    # 1. Create history-aware retriever
    history_aware_retriever = create_history_aware_retriever(
        llm=llm,
        retriever=retriever,
        prompt=CONTEXTUALIZE_Q_PROMPT,
    )

    # 2. Create document question-answering chain
    question_answer_chain = create_stuff_documents_chain(
        llm=llm,
        prompt=QA_PROMPT,
    )

    # 3. Create full end-to-end conversational retrieval chain
    conversational_rag_chain = create_retrieval_chain(
        retriever=history_aware_retriever,
        combine_docs_chain=question_answer_chain,
    )

    return conversational_rag_chain
