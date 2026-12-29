"""
Offline Unit Tests for Supabase pgvector Multi-Tenant Retrieval & Config Routing.
"""

import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import config
from src.chain import (
    build_rag_chain,
    retrieve_scoped_pgvector_chunks,
    scroll_scoped_pgvector_documents,
)
from src.ingestion import (
    delete_document_chunks_pgvector,
    format_pgvector_literal,
    upsert_document_chunks_pgvector,
)


class _DeterministicFakeEmbeddings:
    model = "models/gemini-embedding-001"

    def _vec(self, text: str) -> list[float]:
        lower = (text or "").lower()
        return [
            1.0 if "kyber" in lower or "ml-kem" in lower else 0.1,
            1.0 if "dilithium" in lower or "ml-dsa" in lower else 0.1,
            1.0 if "summary" in lower or "overview" in lower else 0.1,
            0.5,
        ]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]


class _FakeTableQuery:
    def __init__(self, rows_store: list[dict], table_name: str) -> None:
        self._store = rows_store
        self._table = table_name
        self._op = "select"
        self._filters: list[tuple[str, str, object]] = []
        self._payload = None
        self._range: tuple[int, int] | None = None
        self._orders: list[str] = []

    def upsert(self, rows: list[dict], on_conflict: str = "id"):
        self._op = "upsert"
        self._payload = list(rows)
        return self

    def delete(self):
        self._op = "delete"
        return self

    def select(self, _cols: str):
        self._op = "select"
        return self

    def eq(self, col: str, val: object):
        self._filters.append(("eq", col, val))
        return self

    def in_(self, col: str, vals: list[object]):
        self._filters.append(("in", col, set(vals)))
        return self

    def order(self, col: str):
        self._orders.append(col)
        return self

    def range(self, start: int, end: int):
        self._range = (start, end)
        return self

    def _matches(self, row: dict) -> bool:
        for op, col, val in self._filters:
            if op == "eq" and row.get(col) != val:
                return False
            if op == "in" and row.get(col) not in val:
                return False
        return True

    def execute(self):
        if self._table != "document_chunks":
            raise AssertionError(f"Unexpected table: {self._table}")
        if self._op == "upsert":
            by_id = {r["id"]: r for r in self._store}
            for row in self._payload or []:
                by_id[row["id"]] = dict(row)
            self._store[:] = list(by_id.values())
            return SimpleNamespace(data=self._payload)
        if self._op == "delete":
            kept = [r for r in self._store if not self._matches(r)]
            deleted = [r for r in self._store if self._matches(r)]
            self._store[:] = kept
            return SimpleNamespace(data=deleted)

        matched = [dict(r) for r in self._store if self._matches(r)]
        if self._orders:
            matched.sort(key=lambda r: tuple(str(r.get(c, "")) if c != "chunk_index" else f"{int(r.get(c, 0)):08d}" for c in self._orders))
        if self._range is not None:
            start, end = self._range
            matched = matched[start : end + 1]
        return SimpleNamespace(data=matched)


class _FakeSupabasePgvectorClient:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def table(self, name: str):
        return _FakeTableQuery(self.rows, name)

    def rpc(self, fn_name: str, params: dict):
        if fn_name != "match_document_chunks":
            raise AssertionError(f"Unexpected RPC: {fn_name}")
        q_vec = json.loads(params["query_embedding"])
        uid = params["filter_user_id"]
        doc_ids = set(params["filter_document_ids"] or [])
        k = int(params.get("match_count", 10))

        scored = []
        for row in self.rows:
            if row["user_id"] != uid or row["document_id"] not in doc_ids:
                continue
            r_vec = json.loads(row["embedding"])
            dot = sum(a * b for a, b in zip(q_vec, r_vec))
            scored.append((dot, row))
        scored.sort(key=lambda pair: (-pair[0], int(pair[1]["chunk_index"])))
        results = [
            {
                "id": r["id"],
                "document_id": r["document_id"],
                "chunk_index": r["chunk_index"],
                "content": r["content"],
                "metadata": r["metadata"],
                "similarity": score,
            }
            for score, r in scored[:k]
        ]
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=results))


class TestPgvectorMultichat(unittest.TestCase):
    def test_pgvector_config_routing_precedence(self):
        with (
            patch.object(config, "SUPABASE_URL", "https://demo.supabase.co"),
            patch.object(config, "SUPABASE_SERVICE_ROLE_KEY", "sb_secret_demo"),
            patch.object(config, "QDRANT_URL", ""),
            patch.object(config, "QDRANT_API_KEY", ""),
            patch.object(config, "VECTOR_BACKEND", ""),
            patch.dict(os.environ, {"QDRANT_URL": "", "QDRANT_API_KEY": "", "VECTOR_BACKEND": ""}, clear=False),
        ):
            self.assertTrue(config.is_pgvector_configured())
            self.assertEqual(config.get_active_vector_backend(), "pgvector")

        with (
            patch.object(config, "SUPABASE_URL", "https://demo.supabase.co"),
            patch.object(config, "SUPABASE_SERVICE_ROLE_KEY", "sb_secret_demo"),
            patch.object(config, "QDRANT_URL", "https://qdrant.example:6333"),
            patch.object(config, "QDRANT_API_KEY", "qkey"),
            patch.object(config, "VECTOR_BACKEND", ""),
            patch.dict(
                os.environ,
                {
                    "QDRANT_URL": "https://qdrant.example:6333",
                    "QDRANT_API_KEY": "qkey",
                    "VECTOR_BACKEND": "",
                },
                clear=False,
            ),
        ):
            self.assertFalse(config.is_pgvector_configured())
            self.assertEqual(config.get_active_vector_backend(), "qdrant")

        with (
            patch.object(config, "SUPABASE_URL", "https://demo.supabase.co"),
            patch.object(config, "SUPABASE_SERVICE_ROLE_KEY", "sb_secret_demo"),
            patch.object(config, "QDRANT_URL", "https://qdrant.example:6333"),
            patch.object(config, "QDRANT_API_KEY", "qkey"),
            patch.object(config, "VECTOR_BACKEND", "pgvector"),
            patch.dict(os.environ, {"VECTOR_BACKEND": "pgvector"}, clear=False),
        ):
            self.assertTrue(config.is_pgvector_configured())
            self.assertEqual(config.get_active_vector_backend(), "pgvector")

    def test_pgvector_literal_and_upsert_scroll_delete_isolation(self):
        client = _FakeSupabasePgvectorClient()
        emb = _DeterministicFakeEmbeddings()
        self.assertEqual(format_pgvector_literal([0.5, -1.25]), "[0.5,-1.25]")

        upsert_document_chunks_pgvector(
            client,
            [
                Document(page_content="ML-KEM Kyber lattice handshake.", metadata={"page": 2, "chunk_index": 1}),
                Document(page_content="[Document Overview] Broad summary of PQC paper.", metadata={"page": 1, "chunk_index": 0, "doc_type": "broad_summary"}),
            ],
            emb,
            user_id="user-a",
            document_id="doc-a1",
            file_name="pqc.pdf",
        )
        upsert_document_chunks_pgvector(
            client,
            [Document(page_content="Secret user-B Dilithium budget.", metadata={"page": 1, "chunk_index": 1})],
            emb,
            user_id="user-b",
            document_id="doc-b1",
            file_name="secret.pdf",
        )

        # Empty document list fails closed
        self.assertEqual(scroll_scoped_pgvector_documents(client, "user-a", []), [])
        self.assertEqual(
            retrieve_scoped_pgvector_chunks(client, emb, "user-a", [], "Kyber", use_reranker=False),
            [],
        )

        # Strict isolation by user_id and document_id
        results_a = retrieve_scoped_pgvector_chunks(
            client,
            emb,
            user_id="user-a",
            document_ids=["doc-a1"],
            query="How does Kyber work?",
            use_hybrid=True,
            use_reranker=False,
            retrieval_k=4,
        )
        self.assertTrue(results_a)
        self.assertTrue(all(d.metadata.get("user_id") == "user-a" for d in results_a))
        self.assertFalse(any("Secret user-B" in d.page_content for d in results_a))

        # Delete removes only targeted (user_id, document_id)
        delete_document_chunks_pgvector(client, "user-a", "doc-a1")
        self.assertEqual(scroll_scoped_pgvector_documents(client, "user-a", ["doc-a1"]), [])
        self.assertEqual(len(scroll_scoped_pgvector_documents(client, "user-b", ["doc-b1"])), 1)

    def test_deprecated_embedding_aliases_normalize_to_gemini_embedding_001(self):
        for legacy in (
            "models/gemini-embedding-004",
            "gemini-embedding-004",
            "models/text-embedding-004",
            "text-embedding-004",
            "models/embedding-001",
            "",
        ):
            self.assertEqual(config.normalize_embedding_model(legacy), "models/gemini-embedding-001")

    def test_build_rag_chain_supports_pgvector_client(self):
        client = _FakeSupabasePgvectorClient()
        emb = _DeterministicFakeEmbeddings()
        upsert_document_chunks_pgvector(
            client,
            [Document(page_content="ML-KEM-768 hybrid handshake details.", metadata={"page": 4, "chunk_index": 1})],
            emb,
            user_id="user-pg",
            document_id="doc-pg",
            file_name="pqc.pdf",
        )
        with patch("src.chain.get_llm", return_value=RunnableLambda(lambda _x: "rewritten")):
            chain = build_rag_chain(
                pgvector_client=client,
                embeddings=emb,
                user_id="user-pg",
                document_ids=["doc-pg"],
                use_hybrid=True,
                use_reranker=False,
            )
            self.assertIsNotNone(chain)


if __name__ == "__main__":
    unittest.main()
