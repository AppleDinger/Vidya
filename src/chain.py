"""
Conversational Retrieval & Grounded Prompting Chain for Vidya.

Implements:
1. History-aware query reformulation for follow-up conversational turns.
2. Strict hallucination-resistant system prompting.
3. Direct source citation enforcement (document name + page numbers).
4. End-to-end LCEL retrieval chain returning both final answers and retrieved context documents.
"""

from typing import List, Optional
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

from src.config import (
    DEFAULT_LLM_MODEL,
    DEFAULT_TEMPERATURE,
    DEFAULT_RETRIEVAL_K,
    DEFAULT_HYBRID_CANDIDATES_K,
    DEFAULT_DENSE_WEIGHT,
    DEFAULT_SPARSE_WEIGHT,
    DEFAULT_RERANKER_MODEL,
    get_active_api_key,
)
from src.ingestion import get_all_documents_from_vectorstore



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
2. Missing Information: If the context does not contain sufficient information to answer the question, state:
   "I cannot find this information in the uploaded document(s)."
   Do not guess, apologize profusely, or fabricate plausible answers.
3. Citations: For every major claim, bullet point, or fact you provide, include an inline citation to the source document and page number in the format: [Page X] or [File: filename, Page X].
4. Tone & Clarity: Maintain a structured, professional, and analytical tone. Use markdown headings and bullet points where appropriate for readability.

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
        compressor = FlashrankRerank(model=reranker_model, top_n=retrieval_k)
        return ContextualCompressionRetriever(
            base_compressor=compressor,
            base_retriever=base_retriever,
        )

    return base_retriever


def build_rag_chain(
    vectorstore: Chroma,
    retrieval_k: int = DEFAULT_RETRIEVAL_K,
    model_name: str = DEFAULT_LLM_MODEL,
    api_key: Optional[str] = None,
    use_hybrid: bool = True,
    use_reranker: bool = True,
    dense_weight: float = DEFAULT_DENSE_WEIGHT,
    sparse_weight: float = DEFAULT_SPARSE_WEIGHT,
    candidate_k: int = DEFAULT_HYBRID_CANDIDATES_K,
):
    """
    Constructs a production-grade conversational retrieval chain.

    Pipeline Flow:
    User Input + Chat History
      -> [History-Aware Retriever] -> Standalone Query
      -> [Hybrid Dense + BM25 RRF + FlashRank Reranker] -> Top-K Document Chunks
      -> [Stuff Documents QA Chain with Strict Guardrails]
      -> Grounded Answer with Citations + Inspectable Source Chunks

    Returns:
        A LangChain Runnable returning a dict with keys:
        - "answer": The LLM generated response
        - "context": List of retrieved Document chunks with metadata
    """
    llm = get_llm(model_name=model_name, api_key=api_key)

    retriever = build_hybrid_retriever(
        vectorstore=vectorstore,
        retrieval_k=retrieval_k,
        use_hybrid=use_hybrid,
        use_reranker=use_reranker,
        dense_weight=dense_weight,
        sparse_weight=sparse_weight,
        candidate_k=candidate_k,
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
