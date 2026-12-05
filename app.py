"""
Vidya: Enterprise Document Intelligence & Conversational RAG Assistant
Streamlit Application Entrypoint.
"""

import os
import tempfile
from pathlib import Path
import streamlit as st
from langchain_core.messages import HumanMessage, AIMessage

from src.config import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_RETRIEVAL_K,
    DEFAULT_HYBRID_CANDIDATES_K,
    DEFAULT_DENSE_WEIGHT,
    DEFAULT_LLM_MODEL,
    DEFAULT_EMBEDDING_MODEL,
    AVAILABLE_LLM_MODELS,
    AVAILABLE_EMBEDDING_MODELS,
    is_api_key_configured,
    get_active_api_key,
    UPLOADS_DIR,
    CHROMA_DIR,
)
from src.ingestion import (
    load_pdf,
    chunk_documents,
    create_or_update_vectorstore,
    clear_vectorstore,
)
from src.chain import build_rag_chain

# ==============================================================================
# Page Configuration & Modern Theme Styling
# ==============================================================================
st.set_page_config(
    page_title="Vidya | Document Intelligence & RAG",
    page_icon="📖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for polished, portfolio-grade UI
st.markdown(
    """
    <style>
    /* Main container enhancements */
    .main .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
        max-width: 1100px;
    }
    
    /* Hero Title Card */
    .hero-card {
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.7) 0%, rgba(15, 23, 42, 0.9) 100%);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 12px;
        padding: 1.5rem 1.8rem;
        margin-bottom: 1.5rem;
        backdrop-filter: blur(10px);
    }
    
    .hero-title {
        font-size: 2rem;
        font-weight: 700;
        background: linear-gradient(90deg, #38bdf8, #818cf8, #c084fc);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.3rem;
    }
    
    .hero-subtitle {
        color: #94a3b8;
        font-size: 0.98rem;
        line-height: 1.5;
        margin: 0;
    }
    
    /* Status Badge styling */
    .badge-container {
        display: flex;
        gap: 0.5rem;
        flex-wrap: wrap;
        margin-top: 0.8rem;
    }
    
    .badge {
        font-size: 0.78rem;
        font-weight: 600;
        padding: 0.25rem 0.65rem;
        border-radius: 9999px;
        border: 1px solid rgba(255, 255, 255, 0.15);
        background: rgba(255, 255, 255, 0.05);
        color: #cbd5e1;
    }
    
    .badge-active {
        background: rgba(34, 197, 94, 0.15);
        border-color: rgba(34, 197, 94, 0.4);
        color: #4ade80;
    }
    
    /* Source Chunk Box in expander */
    .source-chunk-card {
        background-color: rgba(15, 23, 42, 0.6);
        border-left: 3px solid #38bdf8;
        border-radius: 6px;
        padding: 0.8rem 1rem;
        margin-bottom: 0.75rem;
        font-size: 0.88rem;
        line-height: 1.5;
    }
    
    .source-meta {
        color: #38bdf8;
        font-weight: 600;
        font-size: 0.8rem;
        margin-bottom: 0.3rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# Session State Initialization
# ==============================================================================
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []  # LangChain message objects

if "messages" not in st.session_state:
    st.session_state.messages = []  # UI display dicts: [{"role": ..., "content": ..., "context": [...]}]

if "vectorstore" not in st.session_state:
    st.session_state.vectorstore = None

if "rag_chain" not in st.session_state:
    st.session_state.rag_chain = None

if "indexed_docs_info" not in st.session_state:
    st.session_state.indexed_docs_info = None

if "chain_config" not in st.session_state:
    st.session_state.chain_config = None


# ==============================================================================
# Sidebar: Document Ingestion, Model Controls & Telemetry
# ==============================================================================
with st.sidebar:
    st.title("⚙️ Vidya Control Panel")
    st.caption("Document Intelligence & Retrieval Config")

    # API Key Handling (Environment variable or direct input for portability)
    user_api_key = get_active_api_key()
    if not is_api_key_configured():
        st.warning("⚠️ Gemini / Google API Key not detected in `.env`.")
        user_api_key = st.text_input(
            "Enter Gemini API Key:",
            type="password",
            help="Your key is kept only in memory during the session. Obtain a free key at https://aistudio.google.com/.",
        )
    else:
        st.success("🔒 Gemini API Key Loaded from `.env`", icon="✅")

    st.markdown("---")
    st.subheader("🤖 Model & Hyperparameters")

    # Model selector: Gemini 2.5 series
    model_options = AVAILABLE_LLM_MODELS
    default_idx = model_options.index(DEFAULT_LLM_MODEL) if DEFAULT_LLM_MODEL in model_options else 0
    selected_llm_model = st.selectbox(
        "LLM Engine",
        options=model_options,
        index=default_idx,
        help="All listed models support Free Tier. Switch between gemini-2.5-flash and gemini-3-flash-preview if a daily quota is reached.",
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
        help="Defaults to gemini-embedding-001; automatically falls back to gemini-embedding-2 when replacing KB if daily quota is reached.",
    )

    uploaded_files = st.file_uploader(
        "Upload Technical / Research PDF(s)",
        type=["pdf"],
        accept_multiple_files=True,
        help="Upload multi-page PDFs to test semantic extraction and grounded citations.",
    )
    append_mode = st.checkbox(
        "Append to existing knowledge base",
        value=False,
        help="Unchecked (default): replaces previous documents so answers only come from your newly uploaded PDF(s).",
    )

    with st.expander("🛠️ Token & Retrieval Hyperparameters", expanded=False):
        chunk_size = st.slider(
            "Chunk Size (Chars)",
            min_value=400,
            max_value=2000,
            value=DEFAULT_CHUNK_SIZE,
            step=100,
            help="Target character length for each recursive text split (~4 chars/token).",
        )
        chunk_overlap = st.slider(
            "Chunk Overlap (Chars)",
            min_value=50,
            max_value=400,
            value=DEFAULT_CHUNK_OVERLAP,
            step=25,
            help="Character overlap to preserve boundary context across chunks.",
        )
        retrieval_k = st.slider(
            "Top-K Retrieval (Final)",
            min_value=2,
            max_value=8,
            value=DEFAULT_RETRIEVAL_K,
            step=1,
            help="Number of top grounded chunks passed to the LLM after fusion/reranking.",
        )
        use_hybrid = st.toggle(
            "Hybrid Search (BM25 + Dense RRF)",
            value=True,
            help="Combines semantic ChromaDB vectors with sparse BM25 keyword matching via Reciprocal Rank Fusion.",
        )
        use_reranker = st.toggle(
            "FlashRank Cross-Encoder Reranker",
            value=True,
            help="Second-stage local ONNX cross-encoder reranking for higher precision.",
        )
        dense_weight = st.slider(
            "Dense vs. Sparse Weight (RRF)",
            min_value=0.1,
            max_value=0.9,
            value=DEFAULT_DENSE_WEIGHT,
            step=0.1,
            disabled=not use_hybrid,
            help="Weight assigned to dense semantic similarity (sparse BM25 gets 1 - dense_weight).",
        )
        sparse_weight = round(1.0 - dense_weight, 2)

    # Ingestion Trigger Button
    if uploaded_files:
        if st.button("🚀 Ingest & Index Document(s)", use_container_width=True, type="primary"):
            if not user_api_key:
                st.error("Please provide a valid Gemini API Key before indexing.")
            else:
                with st.spinner("Processing PDF(s), generating embeddings, and building ChromaDB index..."):
                    try:
                        all_docs = []
                        total_pages = 0

                        # Process each uploaded file
                        for uploaded_file in uploaded_files:
                            # Save to temp file for PyPDFLoader
                            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                                tmp_file.write(uploaded_file.read())
                                tmp_path = tmp_file.name

                            docs = load_pdf(tmp_path)
                            # Overwrite temp path with actual filename for clean citations
                            for doc in docs:
                                doc.metadata["source"] = uploaded_file.name
                                doc.metadata["file_name"] = uploaded_file.name

                            all_docs.extend(docs)
                            total_pages += len(docs)
                            # Cleanup temp file
                            try:
                                os.remove(tmp_path)
                            except OSError:
                                pass

                        # Split documents into chunks
                        chunks = chunk_documents(
                            documents=all_docs,
                            chunk_size=chunk_size,
                            chunk_overlap=chunk_overlap,
                        )

                        # Persist to ChromaDB vector store (replace by default unless append_mode is checked)
                        st.session_state.vectorstore = None
                        vectorstore = create_or_update_vectorstore(
                            chunks=chunks,
                            persist_directory=CHROMA_DIR,
                            api_key=user_api_key,
                            replace_existing=not append_mode,
                            embedding_model=selected_embedding_model,
                        )
                        actual_embed_model = getattr(
                            vectorstore._embedding_function, "model", selected_embedding_model
                        )

                        # Assemble conversational chain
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

                        # Store in session state
                        st.session_state.vectorstore = vectorstore
                        st.session_state.rag_chain = rag_chain
                        st.session_state.chain_config = (
                            selected_llm_model,
                            retrieval_k,
                            use_hybrid,
                            use_reranker,
                            dense_weight,
                        )
                        st.session_state.indexed_docs_info = {
                            "files": [f.name for f in uploaded_files],
                            "pages": total_pages,
                            "chunks": len(chunks),
                            "embedding_model": actual_embed_model,
                        }

                        # Reset chat messages on new document ingestion
                        st.session_state.chat_history = []
                        st.session_state.messages = []

                        st.success(f"Indexed {len(chunks)} chunks across {total_pages} pages!")
                        st.rerun()

                    except Exception as e:
                        st.error(f"Error during document ingestion: {str(e)}")

    # Rebuild chain automatically when sidebar model/retrieval settings change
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

    # System Diagnostics & Architecture Badges
    st.subheader("📊 System Specs")
    retrieval_label = "Hybrid (BM25 + RRF)" if use_hybrid else "Dense Vector"
    rerank_label = " + FlashRank" if use_reranker else ""
    active_embed_display = (st.session_state.indexed_docs_info or {}).get(
        "embedding_model", selected_embedding_model
    )
    st.markdown(
        f"""
        - **LLM Engine:** `{selected_llm_model}`
        - **Temperature:** `0.0` (Deterministic)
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

    # Session Reset Controls
    if st.button("🗑️ Reset Chat & Knowledge Base", use_container_width=True):
        st.session_state.chat_history = []
        st.session_state.messages = []
        st.session_state.vectorstore = None
        st.session_state.rag_chain = None
        st.session_state.indexed_docs_info = None
        clear_vectorstore(CHROMA_DIR)
        st.info("System state and local vector store reset successfully.")
        st.rerun()


# ==============================================================================
# Main Content Area
# ==============================================================================

# Hero Header
st.markdown(
    """
    <div class="hero-card">
        <div class="hero-title">Vidya (विद्या)</div>
        <p class="hero-subtitle">
            Enterprise-Grade Document Intelligence & Grounded Conversational Q&A.
            Extract semantic insights with verifiable, citation-backed sources and zero hallucinations.
        </p>
        <div class="badge-container">
            <span class="badge">Google Gemini 2.5</span>
            <span class="badge">gemini-embedding-001</span>
            <span class="badge">Hybrid BM25 + RRF</span>
            <span class="badge">FlashRank Reranker</span>
            <span class="badge">FastMCP Server</span>
            <span class="badge">Zero-Hallucination Guardrails</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Display empty state instructions if no documents are indexed yet
if not st.session_state.rag_chain:
    st.info(
        "👋 **Welcome to Vidya!** To get started:\n"
        "1. Enter or verify your Gemini API key in the sidebar ([Google AI Studio](https://aistudio.google.com/)).\n"
        "2. Upload one or more PDF documents (e.g., technical papers, financial reports, or legal contracts).\n"
        "3. Click **'Ingest & Index Document(s)'** to generate embeddings and initialize conversational retrieval.",
        icon="💡",
    )

def render_source_chunks(retrieved_docs: list) -> None:
    """Render collapsible source chunk inspector with page lineage and rerank score."""
    if not retrieved_docs:
        return
    with st.expander("🔍 Inspect Retrieved Context & Citations", expanded=False):
        st.caption(
            f"Retrieved {len(retrieved_docs)} grounded chunks to generate this answer:"
        )
        for i, doc in enumerate(retrieved_docs, 1):
            file_name = doc.metadata.get("file_name", "Unknown Document")
            page_num = doc.metadata.get("page", "N/A")
            chunk_idx = doc.metadata.get("chunk_index", "N/A")
            total_chunks = doc.metadata.get("total_chunks", "N/A")
            rel_score = doc.metadata.get("relevance_score")
            score_badge = (
                f" • Rerank Score: {float(rel_score):.4f}"
                if rel_score is not None
                else ""
            )

            st.markdown(
                f"""
                <div class="source-chunk-card">
                    <div class="source-meta">
                        📌 [Chunk {i}/{len(retrieved_docs)}] • Source: {file_name} • Page {page_num} (Chunk #{chunk_idx}/{total_chunks}){score_badge}
                    </div>
                    <div>{doc.page_content}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


# Render Chat History
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

        # Collapsible inspectability for assistant responses
        if msg["role"] == "assistant" and msg.get("context"):
            render_source_chunks(msg["context"])


# ==============================================================================
# Chat Input & Response Generation
# ==============================================================================
user_prompt = st.chat_input("Ask a question about your uploaded document(s)...")

if user_prompt:
    # Validate preconditions
    if not st.session_state.rag_chain:
        st.warning("Please upload and index a PDF document before asking questions.")
    else:
        # 1. Display user message in UI
        st.chat_message("user").markdown(user_prompt)
        st.session_state.messages.append({"role": "user", "content": user_prompt})

        # 2. Invoke Conversational RAG chain (with automatic model fallback on 429/503)
        with st.chat_message("assistant"):
            with st.spinner("Analyzing document embeddings and formulating grounded answer..."):
                try:
                    active_model = selected_llm_model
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
                                active_model = candidate
                                st.info(
                                    f"⚡ Auto-switched from `{selected_llm_model}` to `{candidate}` "
                                    "due to Free Tier rate/quota limits."
                                )
                                break
                            except Exception as fb_exc:
                                last_exc = fb_exc

                        if response is None:
                            raise last_exc

                    answer_text = str(response.get("answer", "No response generated."))
                    retrieved_docs = response.get("context", [])

                    # Render answer
                    st.markdown(answer_text)

                    # Render source inspection expander immediately
                    render_source_chunks(retrieved_docs)

                    # Update session state histories
                    st.session_state.messages.append(
                        {
                            "role": "assistant",
                            "content": answer_text,
                            "context": retrieved_docs,
                        }
                    )

                    # Update LangChain conversational memory
                    st.session_state.chat_history.append(HumanMessage(content=user_prompt))
                    st.session_state.chat_history.append(AIMessage(content=answer_text))

                except Exception as e:
                    err_str = str(e)
                    if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                        error_msg = (
                            f"⚠️ **Rate limit / Free Tier quota reached** for `{selected_llm_model}`. "
                            "Switch the **LLM Engine** in the sidebar (e.g., to `gemini-3-flash-preview`) "
                            "or wait for the quota window to reset."
                        )
                    else:
                        error_msg = f"An error occurred while answering: {err_str}"
                    st.error(error_msg)
                    if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                        with st.expander("Technical Error Details", expanded=False):
                            st.code(err_str)
                    st.session_state.messages.append({"role": "assistant", "content": error_msg})
