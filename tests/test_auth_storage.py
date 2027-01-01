"""Offline unit tests for Phase 06 Auth, Quotas, Schema, and Storage Repository."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import jwt

from src import config


class TestPhase06ConfigAndSchema(unittest.TestCase):
    """Wave 0 tracer: validate Phase 06 config quotas, gating helpers, and SQL DDL."""

    def test_exact_byte_quota_constants(self):
        self.assertEqual(config.MAX_PDF_SIZE_MB, 20)
        self.assertEqual(config.MAX_PDF_SIZE_BYTES, 20 * 1024 * 1024)
        self.assertEqual(config.MAX_PDF_SIZE_BYTES, 20971520)
        self.assertEqual(config.MAX_DOCS_PER_USER, 20)
        self.assertEqual(config.MAX_DOCS_PER_CHAT, 5)
        self.assertEqual(config.GUEST_MAX_PDF_SIZE_MB, 5)
        self.assertEqual(config.GUEST_MAX_PDF_SIZE_BYTES, 5 * 1024 * 1024)
        self.assertEqual(config.GUEST_MAX_PDF_SIZE_BYTES, 5242880)
        self.assertEqual(config.GUEST_MAX_TEMP_DOCS, 1)
        self.assertEqual(config.DEFAULT_TEMPERATURE, 0.0)

    def test_configuration_gating_rejects_placeholders(self):
        with patch.dict(
            os.environ,
            {
                "SUPABASE_URL": "your_supabase_url_here",
                "SUPABASE_SERVICE_ROLE_KEY": "your_supabase_service_role_key_here",
                "QDRANT_URL": "your_qdrant_url_here",
                "QDRANT_API_KEY": "your_qdrant_api_key_here",
                "JWT_SECRET_KEY": "your_jwt_secret_key_here",
            },
            clear=False,
        ):
            self.assertFalse(config.is_supabase_configured())
            self.assertFalse(config.is_qdrant_configured())
            self.assertFalse(config.is_jwt_configured())

        with patch.dict(
            os.environ,
            {
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "service-role-token",
                "QDRANT_URL": "https://example.qdrant.io",
                "QDRANT_API_KEY": "qdrant-token",
                "JWT_SECRET_KEY": "super-secret-signing-key",
            },
            clear=False,
        ):
            self.assertTrue(config.is_supabase_configured())
            self.assertTrue(config.is_qdrant_configured())
            self.assertTrue(config.is_jwt_configured())

    def test_supabase_schema_sql_structure(self):
        schema_path = Path(config.BASE_DIR) / "supabase" / "schema.sql"
        self.assertTrue(schema_path.exists(), "supabase/schema.sql must exist")
        sql = schema_path.read_text(encoding="utf-8")

        for table_name in ("users", "chats", "documents", "chat_documents", "messages"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table_name}", sql)

        self.assertIn("UNIQUE (user_id, file_hash)", sql)
        self.assertIn("PRIMARY KEY (chat_id, document_id)", sql)
        self.assertIn("citations_json jsonb", sql)
        self.assertIn("graph_payload jsonb", sql)
        self.assertIn("ON DELETE CASCADE", sql)


class _StubAuthRepo:
    """Minimal in-memory repo stub for testing src/auth.py in isolation."""

    def __init__(self):
        self.users = {}
        self.documents = {}
        self.chats = {}
        self.chat_documents = set()

    def get_user_by_email(self, email: str):
        return self.users.get(email.lower())

    def create_user(self, email: str, password_hash: str, role: str = "user"):
        user = {
            "id": f"user-{len(self.users) + 1}",
            "email": email.lower(),
            "password_hash": password_hash,
            "role": role,
        }
        self.users[email.lower()] = user
        return dict(user)

    def list_user_documents(self, user_id: str):
        return [dict(d) for d in self.documents.values() if d["user_id"] == user_id]

    def list_user_chats(self, user_id: str):
        return [dict(c) for c in self.chats.values() if c["user_id"] == user_id]

    def create_chat(self, user_id: str, title: str):
        chat = {"id": f"chat-{len(self.chats) + 1}", "user_id": user_id, "title": title}
        self.chats[chat["id"]] = chat
        return dict(chat)

    def attach_document_to_chat(self, chat_id: str, document_id: str, user_id: str):
        self.chat_documents.add((chat_id, document_id))

    def delete_temporary_documents(self, user_id: str, document_ids: list[str]) -> list[str]:
        deleted = []
        for doc_id in list(document_ids):
            doc = self.documents.get(doc_id)
            if doc and doc["user_id"] == user_id and not doc.get("is_demo_seed", False):
                del self.documents[doc_id]
                deleted.append(doc_id)
        return deleted


class TestPhase06Auth(unittest.TestCase):
    """Tests for Argon2id, HS256 JWT, HttpOnly cookies, and Guest/Demo quotas."""

    def test_argon2id_hash_and_verify(self):
        from src.auth import hash_password, verify_password

        pw_hash = hash_password("correct-horse-battery-staple")
        self.assertTrue(pw_hash.startswith("$argon2id$"))
        self.assertTrue(verify_password(pw_hash, "correct-horse-battery-staple"))
        self.assertFalse(verify_password(pw_hash, "wrong-password"))
        self.assertFalse(verify_password("not-a-valid-hash", "secret"))

    def test_jwt_roundtrip_and_rejects_expired_or_tampered(self):
        from src.auth import create_access_token, decode_access_token

        secret = "unit-test-jwt-secret-32-bytes-minimum"
        token = create_access_token(
            user_id="u-123",
            email="alice@example.com",
            role="user",
            secret=secret,
            ttl_hours=2,
        )
        payload = decode_access_token(token, secret=secret)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["user_id"], "u-123")
        self.assertEqual(payload["email"], "alice@example.com")
        self.assertEqual(payload["role"], "user")

        # Tampered token signature must be rejected
        tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
        self.assertIsNone(decode_access_token(tampered, secret=secret))

        # Wrong secret must be rejected
        self.assertIsNone(decode_access_token(token, secret="wrong-secret-key-at-least-32-bytes-long"))

        # Expired token must be rejected
        expired_payload = {
            "sub": "u-123",
            "user_id": "u-123",
            "email": "alice@example.com",
            "role": "user",
            "iat": datetime.now(timezone.utc) - timedelta(hours=5),
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        }
        expired_token = jwt.encode(expired_payload, secret, algorithm="HS256")
        self.assertIsNone(decode_access_token(expired_token, secret=secret))

    def test_httponly_cookie_formatting_and_reader(self):
        from src.auth import (
            build_logout_cookie_header,
            build_session_cookie_header,
            read_session_token_from_cookies,
        )

        header = build_session_cookie_header("tok.abc.xyz", max_age_seconds=3600, secure=True)
        self.assertIn("vidya_session=tok.abc.xyz", header)
        self.assertIn("HttpOnly", header)
        self.assertIn("SameSite=Lax", header)
        self.assertIn("Path=/", header)
        self.assertIn("Secure", header)

        logout_header = build_logout_cookie_header(secure=False)
        self.assertIn("vidya_session=", logout_header)
        self.assertIn("Max-Age=0", logout_header)
        self.assertIn("HttpOnly", logout_header)

        self.assertEqual(
            read_session_token_from_cookies({"vidya_session": "tok.abc.xyz"}),
            "tok.abc.xyz",
        )
        self.assertIsNone(read_session_token_from_cookies({}))
        self.assertIsNone(read_session_token_from_cookies(None))

    def test_register_and_authenticate_user(self):
        from src.auth import (
            AuthError,
            EmailNotFoundError,
            authenticate_user,
            change_user_password,
            delete_user_account,
            register_user,
        )
        from src.storage import InMemoryStorageRepository

        repo = _StubAuthRepo()
        with self.assertRaises(EmailNotFoundError):
            authenticate_user(repo, "missing@example.com", "any-pass")
        created = register_user(repo, "User@Example.com", "strong-pass")
        self.assertEqual(created["email"], "user@example.com")

        mem_repo = InMemoryStorageRepository()
        bob = register_user(mem_repo, "bob@example.com", "old-pass-123")
        self.assertTrue(change_user_password(mem_repo, bob["id"], "old-pass-123", "new-pass-456"))
        with self.assertRaises(AuthError):
            authenticate_user(mem_repo, "bob@example.com", "old-pass-123")
        authed = authenticate_user(mem_repo, "bob@example.com", "new-pass-456")
        self.assertEqual(authed["id"], bob["id"])
        self.assertTrue(delete_user_account(mem_repo, bob["id"]))
        self.assertIsNone(mem_repo.get_user_by_id(bob["id"]))
        self.assertNotIn("password_hash", created)

        with self.assertRaises(AuthError):
            register_user(repo, "user@example.com", "another-pass")

        authed = authenticate_user(repo, "user@example.com", "strong-pass")
        self.assertEqual(authed["id"], created["id"])
        self.assertNotIn("password_hash", authed)

        with self.assertRaises(AuthError):
            authenticate_user(repo, "user@example.com", "wrong-pass")

    def test_guest_exact_byte_quota_and_logout_cleanup(self):
        from src.auth import (
            QuotaExceededError,
            login_guest_demo,
            logout_guest_session,
            validate_guest_upload_quota,
        )

        # Exact 5 MB passes; 5 MB + 1 byte fails; 2nd temp PDF fails
        validate_guest_upload_quota(5 * 1024 * 1024, current_temp_count=0)
        with self.assertRaises(QuotaExceededError):
            validate_guest_upload_quota(5 * 1024 * 1024 + 1, current_temp_count=0)
        with self.assertRaises(QuotaExceededError):
            validate_guest_upload_quota(1024, current_temp_count=1)

        repo = _StubAuthRepo()
        guest = login_guest_demo(repo)
        self.assertEqual(guest["role"], "guest")
        self.assertEqual(guest["email"], config.DEMO_GUEST_EMAIL)

        repo.documents["seed-1"] = {
            "id": "seed-1",
            "user_id": guest["id"],
            "file_name": "Partially_Hybrid_PQC_Auth.pdf",
            "is_demo_seed": True,
        }
        repo.documents["temp-1"] = {
            "id": "temp-1",
            "user_id": guest["id"],
            "file_name": "visitor_temp.pdf",
            "is_demo_seed": False,
        }

        deleted_vectors = []
        deleted_count = logout_guest_session(
            repo,
            user_id=guest["id"],
            temp_doc_ids=["seed-1", "temp-1"],
            vector_delete_fn=lambda ids: deleted_vectors.extend(ids),
        )
        self.assertEqual(deleted_count, 1)
        self.assertEqual(deleted_vectors, ["temp-1"])
        self.assertIn("seed-1", repo.documents)
        self.assertNotIn("temp-1", repo.documents)


class TestPhase06StorageRepository(unittest.TestCase):
    """Tests for SHA-256 deduplication, exact-byte/count quotas, and 5-table CRUD."""

    def test_compute_sha256(self):
        from src.storage import compute_sha256

        digest = compute_sha256(b"hello-vidya")
        self.assertEqual(len(digest), 64)
        self.assertEqual(digest, digest.lower())
        self.assertEqual(digest, compute_sha256(b"hello-vidya"))

    def test_user_exact_byte_and_document_count_quotas(self):
        from src.auth import QuotaExceededError
        from src.storage import InMemoryStorageRepository, validate_upload_quota

        # Exact 20 MB passes; 20 MB + 1 byte fails
        validate_upload_quota(20 * 1024 * 1024, existing_doc_count=0, role="user")
        with self.assertRaises(QuotaExceededError):
            validate_upload_quota(20 * 1024 * 1024 + 1, existing_doc_count=0, role="user")

        repo = InMemoryStorageRepository()
        user = repo.create_user("quota@example.com", "$argon2id$hash", role="user")

        # 20 distinct PDFs succeed; 21st fails
        for idx in range(20):
            doc = repo.upload_pdf_document(
                user_id=user["id"],
                file_name=f"doc_{idx}.pdf",
                pdf_bytes=f"%PDF-1.4\ncontent-{idx}".encode("utf-8"),
                role="user",
            )
            self.assertFalse(doc["deduplicated"])

        with self.assertRaises(QuotaExceededError):
            repo.upload_pdf_document(
                user_id=user["id"],
                file_name="doc_21.pdf",
                pdf_bytes=b"%PDF-1.4\ncontent-21",
                role="user",
            )

    def test_sha256_deduplication_and_user_isolation(self):
        from src.storage import InMemoryStorageRepository

        repo = InMemoryStorageRepository()
        u1 = repo.create_user("u1@example.com", "$argon2id$h1", role="user")
        u2 = repo.create_user("u2@example.com", "$argon2id$h2", role="user")

        pdf_bytes = b"%PDF-1.4\nshared-research-paper"
        first = repo.upload_pdf_document(u1["id"], "paper.pdf", pdf_bytes)
        second = repo.upload_pdf_document(u1["id"], "paper_copy.pdf", pdf_bytes)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(repo.storage_upload_count, 1)
        self.assertEqual(first["storage_path"], f"{u1['id']}/{first['file_hash']}.pdf")

        # Different user uploading same bytes gets separate user-scoped storage path
        other = repo.upload_pdf_document(u2["id"], "paper.pdf", pdf_bytes)
        self.assertFalse(other["deduplicated"])
        self.assertNotEqual(other["id"], first["id"])
        self.assertEqual(other["storage_path"], f"{u2['id']}/{other['file_hash']}.pdf")
        self.assertEqual(repo.storage_upload_count, 2)

    def test_chat_documents_idempotency_and_five_pdf_limit(self):
        from src.auth import QuotaExceededError
        from src.storage import InMemoryStorageRepository

        repo = InMemoryStorageRepository()
        user = repo.create_user("chats@example.com", "$argon2id$hash", role="user")
        chat = repo.create_chat(user["id"], "Multi-PDF Chat")

        docs = [
            repo.upload_pdf_document(user["id"], f"p{i}.pdf", f"%PDF-{i}".encode("utf-8"))
            for i in range(6)
        ]

        # Attach 1st doc twice -> idempotent, counts as 1
        repo.attach_document_to_chat(chat["id"], docs[0]["id"], user["id"])
        repo.attach_document_to_chat(chat["id"], docs[0]["id"], user["id"])
        self.assertEqual(len(repo.list_chat_documents(chat["id"], user["id"])), 1)

        # Attach docs 1..4 -> total 5
        for i in range(1, 5):
            repo.attach_document_to_chat(chat["id"], docs[i]["id"], user["id"])
        self.assertEqual(len(repo.list_chat_documents(chat["id"], user["id"])), 5)

        # 6th distinct PDF must raise QuotaExceededError
        with self.assertRaises(QuotaExceededError):
            repo.attach_document_to_chat(chat["id"], docs[5]["id"], user["id"])

        # Detach works
        self.assertTrue(repo.detach_document_from_chat(chat["id"], docs[0]["id"], user["id"]))
        self.assertEqual(len(repo.list_chat_documents(chat["id"], user["id"])), 4)

    def test_five_table_crud_and_jsonb_roundtrip(self):
        from src.storage import InMemoryStorageRepository

        repo = InMemoryStorageRepository()
        user = repo.create_user("crud@example.com", "$argon2id$hash", role="user")
        self.assertEqual(repo.get_user_by_id(user["id"])["email"], "crud@example.com")

        chat = repo.create_chat(user["id"], "Initial Title")
        renamed = repo.rename_chat(chat["id"], user["id"], "Renamed Title")
        self.assertEqual(renamed["title"], "Renamed Title")
        self.assertEqual(len(repo.list_user_chats(user["id"])), 1)

        citations = [{"page": 2, "source": "paper.pdf", "snippet": "ML-KEM-768"}]
        graph = {"nodes": [{"id": "n1", "label": "ML-KEM"}], "edges": []}
        repo.save_message(chat["id"], user["id"], "user", "What is ML-KEM?")
        repo.save_message(
            chat["id"],
            user["id"],
            "assistant",
            "ML-KEM is a post-quantum KEM [Page 2].",
            citations_json=citations,
            graph_payload=graph,
        )

        history = repo.load_chat_messages(chat["id"], user["id"])
        self.assertEqual(len(history), 2)
        self.assertEqual(history[1]["citations_json"], citations)
        self.assertEqual(history[1]["graph_payload"], graph)

        self.assertTrue(repo.delete_chat(chat["id"], user["id"]))
        self.assertEqual(repo.list_user_chats(user["id"]), [])
        self.assertEqual(repo.load_chat_messages(chat["id"], user["id"]), [])

    def test_email_syntax_and_typo_validation(self):
        from src.auth import AuthError, register_user, validate_email_syntax
        from src.storage import InMemoryStorageRepository

        self.assertEqual(validate_email_syntax("  Alice.Dev+1@Gmail.com "), "alice.dev+1@gmail.com")
        self.assertEqual(validate_email_syntax("guest@vidya.demo"), "guest@vidya.demo")

        for bad in ("notanemail", "a@b", "a..b@gmail.com", "user@domain..com", "user name@gmail.com", "user@-bad.com"):
            with self.assertRaises(AuthError, msg=f"Expected rejection for {bad}"):
                validate_email_syntax(bad)

        repo = InMemoryStorageRepository()
        with self.assertRaises(AuthError) as ctx:
            register_user(repo, "ram@gmial.com", "strong-pass")
        self.assertIn("gmail.com", str(ctx.exception))

    def test_storage_sanitizes_nul_bytes_across_chats_docs_and_messages(self):
        from src.storage import InMemoryStorageRepository

        repo = InMemoryStorageRepository()
        user = repo.create_user("nul@example.com", "$argon2id$hash", role="user")
        chat = repo.create_chat(user["id"], "Chat\x00 Title")
        self.assertEqual(chat["title"], "Chat Title")

        doc = repo.upload_pdf_document(user["id"], "PANGU\x00.pdf", b"%PDF-1.4\npangu")
        self.assertEqual(doc["file_name"], "PANGU.pdf")

        saved = repo.save_message(
            chat["id"],
            user["id"],
            "assistant",
            "Answer with\x00 null",
            citations_json=[{"page_content": "Qi Tian\x00 , Fellow", "metadata": {"file_name": "PANGU\x00.pdf", "page": 1}}],
            graph_payload={"nodes": [{"label": "3DEST\x00"}]},
        )
        self.assertEqual(saved["content"], "Answer with null")
        self.assertEqual(saved["citations_json"][0]["page_content"], "Qi Tian , Fellow")
        self.assertEqual(saved["citations_json"][0]["metadata"]["file_name"], "PANGU.pdf")
        self.assertEqual(saved["graph_payload"]["nodes"][0]["label"], "3DEST")


if __name__ == "__main__":
    unittest.main()
