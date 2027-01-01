"""
Offline Unit & Integration Tests for Phase 06 Scoped Qdrant Retrieval.

Verifies VEC-01 and VEC-02 using QdrantClient(":memory:") and deterministic
fake embeddings without requiring external Qdrant Cloud or Gemini API keys.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from qdrant_client import QdrantClient, models

# Ensure root directory is on PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.chain import (
    _DeterministicTieBreakRetriever,
    build_qdrant_scope_filter,
    build_scoped_qdrant_retriever,
    retrieve_scoped_qdrant_chunks,
    scroll_scoped_qdrant_documents,
)
from src.ingestion import (
    clear_vectorstore,
    create_or_update_vectorstore,
    delete_document_chunks_qdrant,
    ensure_qdrant_collection,
    get_all_documents_from_vectorstore,
    get_vectorstore,
    upsert_document_chunks_qdrant,
)


class _DeterministicFakeEmbeddings(Embeddings):
    """Deterministic 8-dim keyword-sensitive embeddings for offline Qdrant tests."""

    _KEYWORDS = ("pqc", "lattice", "kyber", "dilithium", "quantum", "secret", "overlap", "alpha")

    def _embed(self, text: str) -> list[float]:
        lowered = (text or "").lower()
        vec = [1.0 if kw in lowered else 0.05 for kw in self._KEYWORDS]
        norm = sum(v * v for v in vec) ** 0.5 or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class TestQdrantMultichat(unittest.TestCase):
    """Offline verification for Qdrant payload indexing & dual-path must filtering."""

    def setUp(self):
        self.client = QdrantClient(":memory:")
        self.embeddings = _DeterministicFakeEmbeddings()
        self.collection = "test_vidya_chunks"

    def test_ensure_qdrant_collection_creates_keyword_payload_indexes(self):
        """VEC-01: ensure_qdrant_collection creates KEYWORD indexes on user_id and document_id."""
        with patch.object(
            self.client,
            "create_payload_index",
            wraps=self.client.create_payload_index,
        ) as spy_index:
            ensure_qdrant_collection(
                self.client,
                collection_name=self.collection,
                vector_size=8,
            )

        self.assertTrue(self.client.collection_exists(self.collection))
        indexed_fields = {
            call.kwargs["field_name"]: call.kwargs["field_schema"]
            for call in spy_index.call_args_list
        }
        self.assertEqual(
            indexed_fields.get("metadata.user_id"),
            models.PayloadSchemaType.KEYWORD,
        )
        self.assertEqual(
            indexed_fields.get("metadata.document_id"),
            models.PayloadSchemaType.KEYWORD,
        )

    def test_build_qdrant_scope_filter_and_validation(self):
        """VEC-02: build_qdrant_scope_filter requires non-empty user_id and document_ids."""
        with self.assertRaises(ValueError):
            build_qdrant_scope_filter("", ["doc-1"])
        with self.assertRaises(ValueError):
            build_qdrant_scope_filter("user-1", [])

        scope_filter = build_qdrant_scope_filter("user-1", ["doc-1", "doc-2"])
        self.assertEqual(len(scope_filter.must), 2)
        keys = {cond.key for cond in scope_filter.must}
        self.assertEqual(keys, {"metadata.user_id", "metadata.document_id"})

    def test_empty_document_ids_short_circuits_without_querying_qdrant(self):
        """VEC-02: empty active_doc_ids ([]) short-circuits without calling Qdrant."""
        ensure_qdrant_collection(self.client, collection_name=self.collection, vector_size=8)
        with (
            patch.object(self.client, "scroll", side_effect=AssertionError("scroll must not be called")),
            patch.object(self.client, "query_points", side_effect=AssertionError("query_points must not be called")),
        ):
            scrolled = scroll_scoped_qdrant_documents(
                self.client,
                user_id="user-a",
                document_ids=[],
                collection_name=self.collection,
            )
            chunks = retrieve_scoped_qdrant_chunks(
                self.client,
                self.embeddings,
                user_id="user-a",
                document_ids=[],
                query="pqc lattice",
                collection_name=self.collection,
                use_reranker=False,
            )
            retriever = build_scoped_qdrant_retriever(
                self.client,
                self.embeddings,
                user_id="user-a",
                document_ids=[],
                collection_name=self.collection,
                use_reranker=False,
            )
            retriever_docs = retriever.invoke("pqc lattice")

        self.assertEqual(scrolled, [])
        self.assertEqual(chunks, [])
        self.assertEqual(retriever_docs, [])

    def test_cross_user_and_cross_chat_isolation_dense_and_bm25(self):
        """VEC-02: User A Chat 1 never retrieves User B chunks or User A's unattached Doc 2."""
        upsert_document_chunks_qdrant(
            self.client,
            [
                Document(page_content="User A Doc 1 discusses Kyber PQC lattice handshakes.", metadata={"page": 1, "file_name": "a1.pdf"}),
            ],
            self.embeddings,
            user_id="user-a",
            document_id="doc-a1",
            collection_name=self.collection,
            vector_size=8,
        )
        upsert_document_chunks_qdrant(
            self.client,
            [
                Document(page_content="User A Doc 2 discusses Dilithium secret signatures.", metadata={"page": 2, "file_name": "a2.pdf"}),
            ],
            self.embeddings,
            user_id="user-a",
            document_id="doc-a2",
            collection_name=self.collection,
            vector_size=8,
        )
        upsert_document_chunks_qdrant(
            self.client,
            [
                Document(page_content="User B Doc 1 contains confidential quantum lattice secret.", metadata={"page": 1, "file_name": "b1.pdf"}),
            ],
            self.embeddings,
            user_id="user-b",
            document_id="doc-b1",
            collection_name=self.collection,
            vector_size=8,
        )

        # Hybrid (dense + BM25) scoped to User A + Chat 1 ([doc-a1])
        hybrid_results = retrieve_scoped_qdrant_chunks(
            self.client,
            self.embeddings,
            user_id="user-a",
            document_ids=["doc-a1"],
            query="secret lattice quantum",
            collection_name=self.collection,
            retrieval_k=5,
            use_hybrid=True,
            use_reranker=False,
        )
        self.assertEqual(len(hybrid_results), 1)
        self.assertEqual(hybrid_results[0].metadata["user_id"], "user-a")
        self.assertEqual(hybrid_results[0].metadata["document_id"], "doc-a1")

        # Dense-only scoped to User A + Chat 1 ([doc-a1])
        dense_results = retrieve_scoped_qdrant_chunks(
            self.client,
            self.embeddings,
            user_id="user-a",
            document_ids=["doc-a1"],
            query="secret lattice quantum",
            collection_name=self.collection,
            retrieval_k=5,
            use_hybrid=False,
            use_reranker=False,
        )
        self.assertEqual(len(dense_results), 1)
        self.assertEqual(dense_results[0].metadata["document_id"], "doc-a1")

        # BM25 scroll corpus must also exclude doc-a2 and doc-b1
        bm25_corpus = scroll_scoped_qdrant_documents(
            self.client,
            user_id="user-a",
            document_ids=["doc-a1"],
            collection_name=self.collection,
        )
        self.assertEqual([d.metadata["document_id"] for d in bm25_corpus], ["doc-a1"])

    def test_overlapping_chunks_isolated_and_deterministic_tie_break(self):
        """VEC-02: Overlapping chunks preserve (document_id, chunk_index) and break ties by chunk_index."""
        upsert_document_chunks_qdrant(
            self.client,
            [
                Document(page_content="Overlap segment alpha PQC boundary part two.", metadata={"page": 1, "chunk_index": 2}),
                Document(page_content="Overlap segment alpha PQC boundary part one.", metadata={"page": 1, "chunk_index": 1}),
            ],
            self.embeddings,
            user_id="user-a",
            document_id="doc-overlap",
            collection_name=self.collection,
            vector_size=8,
        )

        scrolled = scroll_scoped_qdrant_documents(
            self.client,
            user_id="user-a",
            document_ids=["doc-overlap"],
            collection_name=self.collection,
        )
        self.assertEqual([d.metadata["chunk_index"] for d in scrolled], [1, 2])

        # Verify _DeterministicTieBreakRetriever breaks equal relevance_score ties by chunk_index ascending
        class _StaticTieRetriever:
            def invoke(self, _query: str):
                return [
                    Document(page_content="chunk 3", metadata={"document_id": "doc-overlap", "chunk_index": 3, "relevance_score": 0.9}),
                    Document(page_content="chunk 1", metadata={"document_id": "doc-overlap", "chunk_index": 1, "relevance_score": 0.9}),
                    Document(page_content="chunk 2", metadata={"document_id": "doc-overlap", "chunk_index": 2, "relevance_score": 0.9}),
                ]

        # Bypass BaseRetriever field validation by testing sorting via object.__new__ or simple subclass
        from langchain_core.retrievers import BaseRetriever

        class _StubBase(BaseRetriever):
            def _get_relevant_documents(self, query: str, *, run_manager=None):
                return _StaticTieRetriever().invoke(query)

        tie_breaker = _DeterministicTieBreakRetriever(inner_retriever=_StubBase(), top_k=3)
        ordered = tie_breaker.invoke("overlap")
        self.assertEqual([d.metadata["chunk_index"] for d in ordered], [1, 2, 3])

    def test_delete_document_chunks_qdrant_and_chromadb_exports_intact(self):
        """VEC-01: delete_document_chunks_qdrant removes only targeted doc; Chroma exports remain."""
        upsert_document_chunks_qdrant(
            self.client,
            [Document(page_content="Doc 1 content", metadata={"page": 1})],
            self.embeddings,
            user_id="user-a",
            document_id="doc-1",
            collection_name=self.collection,
            vector_size=8,
        )
        upsert_document_chunks_qdrant(
            self.client,
            [Document(page_content="Doc 2 content", metadata={"page": 1})],
            self.embeddings,
            user_id="user-a",
            document_id="doc-2",
            collection_name=self.collection,
            vector_size=8,
        )

        delete_document_chunks_qdrant(
            self.client,
            user_id="user-a",
            document_id="doc-1",
            collection_name=self.collection,
        )

        remaining = scroll_scoped_qdrant_documents(
            self.client,
            user_id="user-a",
            document_ids=["doc-1", "doc-2"],
            collection_name=self.collection,
        )
        self.assertEqual([d.metadata["document_id"] for d in remaining], ["doc-2"])

        # Verify legacy ChromaDB exports used by src/mcp_server.py and src/eval_scoring.py
        for fn in (create_or_update_vectorstore, get_vectorstore, get_all_documents_from_vectorstore, clear_vectorstore):
            self.assertTrue(callable(fn))

    def test_upload_skips_dimension_probe_when_collection_exists(self):
        """Existing Qdrant collection skips embed_query('dimension probe') on upload."""
        ensure_qdrant_collection(self.client, collection_name=self.collection, vector_size=8)
        with patch.object(self.embeddings, "embed_query", side_effect=AssertionError("dimension probe must be skipped")):
            count = upsert_document_chunks_qdrant(
                self.client,
                [Document(page_content="Fast upload chunk", metadata={"page": 1})],
                self.embeddings,
                user_id="user-fast",
                document_id="doc-fast",
                collection_name=self.collection,
            )
        self.assertEqual(count, 1)

    def test_broad_summary_file_generation_and_summary_routing(self):
        """generate_broad_summary_file writes .md summary and _SummaryAwareRetriever prioritizes it."""
        import tempfile
        from src.chain import _SummaryAwareRetriever, is_broad_summary_query
        from src.ingestion import generate_broad_summary_file

        chunks = [
            Document(page_content="Abstract: Hybrid PQC authentication combines ML-KEM and ECDSA.", metadata={"page": 1, "chunk_index": 1, "total_chunks": 2}),
            Document(page_content="Conclusion: Lattice-based handshakes add minimal latency.", metadata={"page": 2, "chunk_index": 2, "total_chunks": 2}),
        ]
        with tempfile.TemporaryDirectory() as tmpdir, patch("src.ingestion.get_active_api_key", return_value=""):
            summary_path, summary_doc = generate_broad_summary_file(
                chunks=chunks,
                file_name="pqc_paper.pdf",
                output_dir=Path(tmpdir),
                file_hash="abcdef1234567890",
            )
            self.assertTrue(summary_path.exists())
            self.assertIn("[Page 1]", summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary_doc.metadata.get("doc_type"), "broad_summary")

        self.assertTrue(is_broad_summary_query("summarise the paper"))
        self.assertTrue(is_broad_summary_query("Give me an overview and key takeaways"))
        self.assertFalse(is_broad_summary_query("What is ML-KEM-768?"))

        upsert_document_chunks_qdrant(
            self.client,
            [summary_doc] + chunks,
            self.embeddings,
            user_id="user-sum",
            document_id="doc-sum",
            collection_name=self.collection,
            vector_size=8,
        )
        base_ret = build_scoped_qdrant_retriever(
            self.client,
            self.embeddings,
            user_id="user-sum",
            document_ids=["doc-sum"],
            collection_name=self.collection,
            retrieval_k=2,
            use_reranker=False,
        )
        aware = _SummaryAwareRetriever(
            inner_retriever=base_ret,
            corpus_loader=lambda: scroll_scoped_qdrant_documents(
                self.client, user_id="user-sum", document_ids=["doc-sum"], collection_name=self.collection
            ),
        )
        broad_results = aware.invoke("summarise the paper")
        self.assertTrue(broad_results)
        self.assertEqual(broad_results[0].metadata.get("doc_type"), "broad_summary")

    def test_qdrant_upsert_sanitizes_nul_bytes_and_skips_empty_chunks(self):
        """Qdrant upsert strips NUL bytes from content/metadata and drops NUL-only chunks."""
        count = upsert_document_chunks_qdrant(
            self.client,
            [
                Document(
                    page_content="Pangu-Weather\x00 transformer.",
                    metadata={"page": 1, "chunk_index": 1, "title": "PANGU\x00"},
                ),
                Document(page_content="\x00\x00", metadata={"page": 2, "chunk_index": 2}),
            ],
            self.embeddings,
            user_id="user-q-nul",
            document_id="doc-q-nul",
            collection_name=self.collection,
            vector_size=8,
            file_name="PANGU\x00.pdf",
        )
        self.assertEqual(count, 1)
        scrolled = scroll_scoped_qdrant_documents(
            self.client,
            user_id="user-q-nul",
            document_ids=["doc-q-nul"],
            collection_name=self.collection,
        )
        self.assertEqual(len(scrolled), 1)
        self.assertEqual(scrolled[0].page_content, "Pangu-Weather transformer.")
        self.assertEqual(scrolled[0].metadata.get("title"), "PANGU")
        self.assertEqual(scrolled[0].metadata.get("file_name"), "PANGU.pdf")


if __name__ == "__main__":
    unittest.main(verbosity=2)
