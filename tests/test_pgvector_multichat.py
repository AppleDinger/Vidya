"""
Offline Unit Tests for Supabase pgvector Multi-Tenant Retrieval & Config Routing.
"""

import json
import os
import re
import sys
import tempfile
import threading
import time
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
    _FLASHRANK_CACHE,
    build_rag_chain,
    retrieve_scoped_pgvector_chunks,
    scroll_scoped_pgvector_documents,
)
from src.ingestion import (
    BackgroundUploadManager,
    IngestionCancelledError,
    chunk_documents,
    delete_document_chunks_pgvector,
    extract_text_content,
    format_pgvector_literal,
    generate_broad_summary_file,
    load_pdf,
    sanitize_json_value,
    sanitize_metadata,
    sanitize_text,
    upsert_document_chunks_pgvector,
)
from src.storage import InMemoryStorageRepository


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
                serialized = json.dumps(row, allow_nan=False)
                if re.search(r"(?<!\\)(?:\\\\)*\\u0000", serialized):
                    raise RuntimeError(
                        "{'message': 'unsupported Unicode escape sequence', 'code': '22P05', "
                        "'hint': None, 'details': '\\u0000 cannot be converted to text.'}"
                    )
                serialized.encode("utf-8")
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

    def test_extract_text_content_and_flashrank_attribute_error_fallback(self):
        self.assertEqual(
            extract_text_content([{"type": "text", "text": "Part 1"}, {"type": "text", "text": "Part 2"}]),
            "Part 1\n\nPart 2",
        )
        client = _FakeSupabasePgvectorClient()
        emb = _DeterministicFakeEmbeddings()
        upsert_document_chunks_pgvector(
            client,
            [Document(page_content="ML-KEM-768 hybrid key exchange details.", metadata={"page": 4, "chunk_index": 1})],
            emb,
            user_id="user-fr",
            document_id="doc-fr",
            file_name="pqc.pdf",
        )
        _FLASHRANK_CACHE.clear()
        with patch(
            "src.chain.FlashrankRerank",
            side_effect=AttributeError("'Tokenizer' object has no attribute 'enable_truncation'"),
        ):
            hits = retrieve_scoped_pgvector_chunks(
                client,
                emb,
                user_id="user-fr",
                document_ids=["doc-fr"],
                query="ML-KEM-768",
                use_hybrid=True,
                use_reranker=True,
                retrieval_k=2,
            )
        self.assertEqual(len(hits), 1)
        self.assertIn("ML-KEM-768", hits[0].page_content)

    def test_background_upload_persists_across_chats_and_cancels_on_manual_or_logout(self):
        repo = InMemoryStorageRepository()
        user = repo.create_user("bg@example.com", "hash", role="user")
        chat1 = repo.create_chat(user["id"], "Chat 1")
        _chat2 = repo.create_chat(user["id"], "Chat 2")

        manager = BackgroundUploadManager()
        sample_docs = [Document(page_content="Hybrid PQC V2V authentication overview.", metadata={"page": 1})]
        sample_chunks = [Document(page_content="Hybrid PQC V2V authentication overview.", metadata={"page": 1, "chunk_index": 1})]
        pg_client = _FakeSupabasePgvectorClient()
        emb = _DeterministicFakeEmbeddings()

        with (
            patch("src.ingestion.load_pdf", return_value=sample_docs),
            patch("src.ingestion.chunk_documents", return_value=sample_chunks),
            patch(
                "src.ingestion.generate_broad_summary_file",
                return_value=(Path("summary.md"), Document(page_content="Summary", metadata={"page": 1, "chunk_index": 0, "doc_type": "broad_summary"})),
            ),
        ):
            job = manager.submit_upload_job(
                user_id=user["id"],
                user_role="user",
                target_chat_id=chat1["id"],
                target_chat_title=chat1["title"],
                file_payloads=[("pqc.pdf", b"%PDF-1.4\nfake\n")],
                chunk_size=1000,
                chunk_overlap=200,
                llm_model="gemini-2.5-flash",
                embedding_model="models/gemini-embedding-001",
                api_key="",
                repo=repo,
                upsert_fn=lambda ch, u, d, fn, c_cb, p_cb: upsert_document_chunks_pgvector(
                    pg_client, ch, emb, user_id=u, document_id=d, file_name=fn, cancel_check=c_cb, progress_callback=p_cb
                ),
                delete_fn=lambda u, d: delete_document_chunks_pgvector(pg_client, u, d),
            )

            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                snap = next(j for j in manager.list_user_jobs(user["id"]) if j["job_id"] == job.job_id)
                if snap["status"] != "running":
                    break
                time.sleep(0.05)

            snap = next(j for j in manager.list_user_jobs(user["id"]) if j["job_id"] == job.job_id)
            self.assertEqual(snap["status"], "completed")
            self.assertEqual(len(repo.list_chat_documents(chat1["id"], user["id"])), 1)
            self.assertEqual(len(repo.list_chat_documents(_chat2["id"], user["id"])), 0)

        # Manual cancel & logout cancel roll back partial writes
        started = threading.Event()
        release = threading.Event()

        def _slow_upsert(chunks, uid, did, fname, cancel_cb, _prog_cb):
            started.set()
            while not cancel_cb():
                if release.wait(0.02):
                    break
            if cancel_cb():
                raise IngestionCancelledError("cancelled")
            return len(chunks)

        with (
            patch("src.ingestion.load_pdf", return_value=sample_docs),
            patch("src.ingestion.chunk_documents", return_value=sample_chunks),
            patch(
                "src.ingestion.generate_broad_summary_file",
                return_value=(Path("summary.md"), Document(page_content="Summary", metadata={"page": 1, "chunk_index": 0, "doc_type": "broad_summary"})),
            ),
        ):
            job2 = manager.submit_upload_job(
                user_id=user["id"],
                user_role="user",
                target_chat_id=_chat2["id"],
                target_chat_title=_chat2["title"],
                file_payloads=[("cancel_me.pdf", b"%PDF-1.4\ncancel\n")],
                chunk_size=1000,
                chunk_overlap=200,
                llm_model="gemini-2.5-flash",
                embedding_model="models/gemini-embedding-001",
                api_key="",
                repo=repo,
                upsert_fn=_slow_upsert,
                delete_fn=lambda u, d: delete_document_chunks_pgvector(pg_client, u, d),
            )
            self.assertTrue(started.wait(3.0))
            cancelled_count = manager.cancel_user_jobs(user["id"], wait_timeout=2.0)
            self.assertEqual(cancelled_count, 1)
            snap2 = next(j for j in manager.list_user_jobs(user["id"]) if j["job_id"] == job2.job_id)
            self.assertEqual(snap2["status"], "cancelled")
            self.assertEqual(len(repo.list_chat_documents(_chat2["id"], user["id"])), 0)

    def test_nul_bytes_and_surrogates_sanitized_for_pgvector_and_background_upload(self):
        """Regression test for PostgreSQL 22P05 ('\\u0000 cannot be converted to text.') on PDFs like PANGU.pdf."""
        # 1. Helper edge cases: NUL bytes, lone surrogates, valid Unicode preserved, non-finite floats
        self.assertEqual(sanitize_text("Qi Tian\x00 , Fellow α°"), "Qi Tian , Fellow α°")
        self.assertEqual(sanitize_text("bad\ud800surrogate"), "badsurrogate")
        cleaned_json = sanitize_json_value(
            {"title\x00": "Paper\x00", "nested": ["a\x00b", {"score": float("nan")}]}
        )
        self.assertEqual(cleaned_json, {"title": "Paper", "nested": ["ab", {"score": None}]})
        self.assertEqual(sanitize_metadata({"creator": "pdfTeX\x00"}), {"creator": "pdfTeX"})

        # 2. load_pdf strips NUL bytes and surrogates from both page_content and metadata
        dirty_pages = [
            Document(
                page_content="Authors: Qi Tian\x00 , Fellow, IEEE\nAbstract: Weather model.",
                metadata={"page": 0, "page_label": "i", "title": "Pangu\x00-Weather", "author": "Huawei\ud800"},
            ),
            Document(page_content="\x00\x00", metadata={"page": 1}),
        ]
        with patch("src.ingestion.PyPDFLoader") as mock_loader_cls, patch("pathlib.Path.exists", return_value=True):
            mock_loader_cls.return_value.load.return_value = dirty_pages
            loaded = load_pdf("PANGU.pdf")
        self.assertEqual(loaded[0].page_content, "Authors: Qi Tian , Fellow, IEEE\nAbstract: Weather model.")
        self.assertEqual(loaded[0].metadata["title"], "Pangu-Weather")
        self.assertEqual(loaded[0].metadata["author"], "Huawei")
        self.assertEqual(loaded[0].metadata["page"], 1)

        # 3. Direct upsert_document_chunks_pgvector sanitizes dirty chunks & skips NUL-only chunks
        client = _FakeSupabasePgvectorClient()
        emb = _DeterministicFakeEmbeddings()
        count = upsert_document_chunks_pgvector(
            client,
            [
                Document(
                    page_content="ML-KEM Kyber\x00 hybrid details.",
                    metadata={"page": 1, "chunk_index": 1, "creator": "LaTeX\x00"},
                ),
                Document(page_content="\x00\x00   ", metadata={"page": 2, "chunk_index": 2}),
            ],
            emb,
            user_id="user-nul",
            document_id="doc-nul",
            file_name="PANGU\x00.pdf",
        )
        self.assertEqual(count, 1)
        self.assertEqual(len(client.rows), 1)
        self.assertNotIn("\x00", client.rows[0]["content"])
        self.assertEqual(client.rows[0]["metadata"]["creator"], "LaTeX")
        self.assertEqual(client.rows[0]["metadata"]["file_name"], "PANGU.pdf")

        # 4. End-to-end BackgroundUploadManager + summary + pgvector upsert with NUL-contaminated PDF
        repo = InMemoryStorageRepository()
        user = repo.create_user("pangu@example.com", "hash", role="user")
        chat = repo.create_chat(user["id"], "Chat 3")
        manager = BackgroundUploadManager()

        with (
            patch("src.ingestion.PyPDFLoader") as mock_loader_cls,
            patch("src.ingestion.get_active_api_key", return_value=""),
            tempfile.TemporaryDirectory() as tmpdir,
            patch("src.ingestion.SUMMARIES_DIR", Path(tmpdir)),
        ):
            mock_loader_cls.return_value.load.return_value = [
                Document(
                    page_content="Pangu-Weather by Qi Tian\x00 , Fellow, IEEE. 3D Earth-Specific Transformer.",
                    metadata={"page": 0, "title": "Pangu\x00"},
                )
            ]
            job = manager.submit_upload_job(
                user_id=user["id"],
                user_role="user",
                target_chat_id=chat["id"],
                target_chat_title=chat["title"],
                file_payloads=[("PANGU.pdf", b"%PDF-1.4\nfake-pangu\n")],
                chunk_size=1000,
                chunk_overlap=200,
                llm_model="gemini-2.5-flash",
                embedding_model="models/gemini-embedding-001",
                api_key="",
                repo=repo,
                upsert_fn=lambda ch, u, d, fn, c_cb, p_cb: upsert_document_chunks_pgvector(
                    client, ch, emb, user_id=u, document_id=d, file_name=fn, cancel_check=c_cb, progress_callback=p_cb
                ),
                delete_fn=lambda u, d: delete_document_chunks_pgvector(client, u, d),
            )
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                snap = next(j for j in manager.list_user_jobs(user["id"]) if j["job_id"] == job.job_id)
                if snap["status"] != "running":
                    break
                time.sleep(0.05)

        snap = next(j for j in manager.list_user_jobs(user["id"]) if j["job_id"] == job.job_id)
        self.assertEqual(snap["status"], "completed", msg=f"Unexpected failure: {snap.get('error')}")
        self.assertEqual(len(repo.list_chat_documents(chat["id"], user["id"])), 1)
        stored_chunks = scroll_scoped_pgvector_documents(client, user["id"], [repo.list_chat_documents(chat["id"], user["id"])[0]["id"]])
        self.assertEqual(len(stored_chunks), 2)
        for doc in stored_chunks:
            self.assertNotIn("\x00", doc.page_content)
            self.assertNotIn("\\u0000", json.dumps(doc.metadata))



if __name__ == "__main__":
    unittest.main()
