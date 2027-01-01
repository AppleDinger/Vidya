"""
Supabase Postgres & Private Storage Repository for Vidya (Phase 06).

Implements SHA-256 PDF deduplication, byte-exact upload/chat quotas,
private `{user_id}/{file_hash}.pdf` object storage, and 5-table relational
CRUD (`users`, `chats`, `documents`, `chat_documents`, `messages`).
Provides `InMemoryStorageRepository` for deterministic offline testing.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from typing import Any
import uuid

from src.auth import QuotaExceededError
from src.config import (
    DEFAULT_EMBEDDING_MODEL,
    GUEST_MAX_PDF_SIZE_BYTES,
    GUEST_MAX_PDF_SIZE_MB,
    GUEST_MAX_TEMP_DOCS,
    MAX_DOCS_PER_CHAT,
    MAX_DOCS_PER_USER,
    MAX_PDF_SIZE_BYTES,
    MAX_PDF_SIZE_MB,
    SUPABASE_SERVICE_ROLE_KEY,
    SUPABASE_STORAGE_BUCKET,
    SUPABASE_URL,
    get_config_value,
    is_supabase_configured,
)
from src.ingestion import sanitize_json_value, sanitize_text


def compute_sha256(file_bytes: bytes) -> str:
    """Compute the 64-character lowercase SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(file_bytes).hexdigest()


def validate_upload_size(size_bytes: int, role: str = "user") -> None:
    """Enforce exact-byte PDF size limits for user (25 MB) or guest (5 MB)."""
    if size_bytes <= 0:
        raise QuotaExceededError("Uploaded PDF must not be empty.")
    if role == "guest":
        if size_bytes > GUEST_MAX_PDF_SIZE_BYTES:
            raise QuotaExceededError(
                f"Guest uploads are limited to {GUEST_MAX_PDF_SIZE_MB} MB "
                f"({GUEST_MAX_PDF_SIZE_BYTES} bytes) per PDF."
            )
    elif size_bytes > MAX_PDF_SIZE_BYTES:
        raise QuotaExceededError(
            f"PDF size exceeds the {MAX_PDF_SIZE_MB} MB ({MAX_PDF_SIZE_BYTES} bytes) limit."
        )


def validate_upload_quota(size_bytes: int, existing_doc_count: int, role: str = "user") -> None:
    """Enforce both exact-byte size and document count quotas for user or guest."""
    validate_upload_size(size_bytes, role=role)
    if role == "guest":
        if existing_doc_count >= GUEST_MAX_TEMP_DOCS:
            raise QuotaExceededError(
                f"Guest accounts are limited to {GUEST_MAX_TEMP_DOCS} temporary PDF per session."
            )
    elif existing_doc_count >= MAX_DOCS_PER_USER:
        raise QuotaExceededError(
            f"Users are limited to {MAX_DOCS_PER_USER} uploaded PDFs."
        )


def _normalize_supabase_url(raw_url: str) -> str:
    """Normalize Supabase URL to its origin (strip trailing / or /rest/v1 suffix)."""
    from urllib.parse import urlparse

    cleaned = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme and parsed.netloc and (not parsed.path or parsed.path.startswith("/rest")):
        return f"{parsed.scheme}://{parsed.netloc}"
    return cleaned


def get_supabase_client() -> Any | None:
    """Return an initialized Supabase client if configured, otherwise None."""
    if not is_supabase_configured():
        return None
    from supabase import create_client

    url = _normalize_supabase_url(get_config_value("SUPABASE_URL", SUPABASE_URL))
    key = get_config_value("SUPABASE_SERVICE_ROLE_KEY", SUPABASE_SERVICE_ROLE_KEY)
    return create_client(url, key)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_storage_path(user_id: str, file_hash: str) -> str:
    return f"{user_id}/{file_hash}.pdf"


class _BaseQuotaMixin:
    """Shared quota, deduplication, and ownership checks across repository backends."""

    def _prepare_upload_metadata(
        self,
        user_id: str,
        file_name: str,
        pdf_bytes: bytes,
        role: str,
        is_demo_seed: bool,
    ) -> tuple[str, int, str, dict[str, Any] | None]:
        size_bytes = len(pdf_bytes)
        validate_upload_size(size_bytes, role=role)
        file_hash = compute_sha256(pdf_bytes)
        existing = self.get_document_by_hash(user_id, file_hash)  # type: ignore[attr-defined]
        if existing is not None:
            return file_hash, size_bytes, existing["storage_path"], existing

        if not is_demo_seed:
            user_docs = self.list_user_documents(user_id)  # type: ignore[attr-defined]
            if role == "guest":
                counted = sum(1 for d in user_docs if not d.get("is_demo_seed", False))
            else:
                counted = len(user_docs)
            validate_upload_quota(size_bytes, counted, role=role)

        return file_hash, size_bytes, _normalize_storage_path(user_id, file_hash), None

    @staticmethod
    def _sanitize_message_payload(
        content: str,
        citations_json: list[dict[str, Any]] | None,
        graph_payload: dict[str, Any] | None,
    ) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
        clean_content = sanitize_text(content)
        clean_citations = sanitize_json_value(citations_json) if citations_json is not None else []
        clean_graph = sanitize_json_value(graph_payload) if graph_payload is not None else {}
        return (
            clean_content,
            clean_citations if isinstance(clean_citations, list) else [],
            clean_graph if isinstance(clean_graph, dict) else {},
        )


class InMemoryStorageRepository(_BaseQuotaMixin):
    """Deterministic offline repository implementing the full 5-table + Storage contract."""

    def __init__(self) -> None:
        self._users: dict[str, dict[str, Any]] = {}
        self._users_by_email: dict[str, str] = {}
        self._chats: dict[str, dict[str, Any]] = {}
        self._documents: dict[str, dict[str, Any]] = {}
        self._chat_documents: list[tuple[str, str, str]] = []
        self._messages: dict[str, list[dict[str, Any]]] = {}
        self._blobs: dict[str, bytes] = {}
        self.storage_upload_count: int = 0

    def create_user(self, email: str, password_hash: str, role: str = "user") -> dict[str, Any]:
        normalized = email.strip().lower()
        if normalized in self._users_by_email:
            raise ValueError(f"User already exists: {normalized}")
        user_id = str(uuid.uuid4())
        row = {
            "id": user_id,
            "email": normalized,
            "password_hash": password_hash,
            "role": role,
            "created_at": _utc_now_iso(),
        }
        self._users[user_id] = row
        self._users_by_email[normalized] = user_id
        return deepcopy(row)

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        user_id = self._users_by_email.get(email.strip().lower())
        return deepcopy(self._users[user_id]) if user_id else None

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        row = self._users.get(user_id)
        return deepcopy(row) if row else None

    def update_user_password(self, user_id: str, new_password_hash: str) -> bool:
        if user_id not in self._users:
            return False
        self._users[user_id]["password_hash"] = new_password_hash
        return True

    def delete_user(self, user_id: str) -> bool:
        row = self._users.pop(user_id, None)
        if not row:
            return False
        self._users_by_email.pop(row["email"], None)
        chat_ids = [cid for cid, c in self._chats.items() if c["user_id"] == user_id]
        for cid in chat_ids:
            self.delete_chat(cid, user_id)
        doc_ids = [did for did, d in self._documents.items() if d["user_id"] == user_id]
        for did in doc_ids:
            doc = self._documents.pop(did, None)
            if doc:
                self._storage_blobs.pop(doc["storage_path"], None)
        return True

    def create_chat(self, user_id: str, title: str) -> dict[str, Any]:
        chat_id = str(uuid.uuid4())
        now = _utc_now_iso()
        row = {
            "id": chat_id,
            "user_id": user_id,
            "title": sanitize_text(title).strip() or "New Chat",
            "created_at": now,
            "updated_at": now,
        }
        self._chats[chat_id] = row
        self._messages[chat_id] = []
        return deepcopy(row)

    def list_user_chats(self, user_id: str) -> list[dict[str, Any]]:
        chats = [deepcopy(c) for c in self._chats.values() if c["user_id"] == user_id]
        chats.sort(key=lambda c: c["updated_at"], reverse=True)
        return chats

    def rename_chat(self, chat_id: str, user_id: str, new_title: str) -> dict[str, Any] | None:
        chat = self._chats.get(chat_id)
        if not chat or chat["user_id"] != user_id:
            return None
        chat["title"] = sanitize_text(new_title).strip() or chat["title"]
        chat["updated_at"] = _utc_now_iso()
        return deepcopy(chat)

    def delete_chat(self, chat_id: str, user_id: str) -> bool:
        chat = self._chats.get(chat_id)
        if not chat or chat["user_id"] != user_id:
            return False
        del self._chats[chat_id]
        self._messages.pop(chat_id, None)
        self._chat_documents = [link for link in self._chat_documents if link[0] != chat_id]
        return True

    def list_user_documents(self, user_id: str) -> list[dict[str, Any]]:
        docs = [deepcopy(d) for d in self._documents.values() if d["user_id"] == user_id]
        docs.sort(key=lambda d: d["created_at"], reverse=True)
        return docs

    def get_document_by_hash(self, user_id: str, file_hash: str) -> dict[str, Any] | None:
        for doc in self._documents.values():
            if doc["user_id"] == user_id and doc["file_hash"] == file_hash:
                return deepcopy(doc)
        return None

    def upload_pdf_document(
        self,
        user_id: str,
        file_name: str,
        pdf_bytes: bytes,
        role: str = "user",
        page_count: int = 0,
        chunk_count: int = 0,
        embedding_model: str = DEFAULT_EMBEDDING_MODEL,
        is_demo_seed: bool = False,
    ) -> dict[str, Any]:
        file_hash, size_bytes, storage_path, existing = self._prepare_upload_metadata(
            user_id=user_id,
            file_name=file_name,
            pdf_bytes=pdf_bytes,
            role=role,
            is_demo_seed=is_demo_seed,
        )
        if existing is not None:
            existing["deduplicated"] = True
            return existing

        self._blobs[storage_path] = pdf_bytes
        self.storage_upload_count += 1

        clean_file_name = sanitize_text(file_name)
        doc_id = str(uuid.uuid4())
        row = {
            "id": doc_id,
            "user_id": user_id,
            "file_name": clean_file_name,
            "file_hash": file_hash,
            "storage_path": storage_path,
            "size_bytes": size_bytes,
            "page_count": page_count,
            "chunk_count": chunk_count,
            "embedding_model": embedding_model,
            "is_demo_seed": is_demo_seed,
            "created_at": _utc_now_iso(),
        }
        self._documents[doc_id] = row
        result = deepcopy(row)
        result["deduplicated"] = False
        return result

    def download_pdf_bytes(self, storage_path: str) -> bytes:
        if storage_path not in self._blobs:
            raise FileNotFoundError(f"Storage object not found: {storage_path}")
        return self._blobs[storage_path]

    def attach_document_to_chat(self, chat_id: str, document_id: str, user_id: str) -> dict[str, Any]:
        chat = self._chats.get(chat_id)
        doc = self._documents.get(document_id)
        if not chat or chat["user_id"] != user_id:
            raise PermissionError("Chat not found or not owned by user.")
        if not doc or doc["user_id"] != user_id:
            raise PermissionError("Document not found or not owned by user.")

        for c_id, d_id, attached_at in self._chat_documents:
            if c_id == chat_id and d_id == document_id:
                return {"chat_id": chat_id, "document_id": document_id, "attached_at": attached_at}

        current = self.list_chat_documents(chat_id, user_id)
        if len(current) >= MAX_DOCS_PER_CHAT:
            raise QuotaExceededError(
                f"Each chat is limited to {MAX_DOCS_PER_CHAT} attached PDFs."
            )

        attached_at = _utc_now_iso()
        self._chat_documents.append((chat_id, document_id, attached_at))
        return {"chat_id": chat_id, "document_id": document_id, "attached_at": attached_at}

    def detach_document_from_chat(self, chat_id: str, document_id: str, user_id: str) -> bool:
        chat = self._chats.get(chat_id)
        if not chat or chat["user_id"] != user_id:
            return False
        before = len(self._chat_documents)
        self._chat_documents = [
            link for link in self._chat_documents if not (link[0] == chat_id and link[1] == document_id)
        ]
        return len(self._chat_documents) < before

    def list_chat_documents(self, chat_id: str, user_id: str) -> list[dict[str, Any]]:
        chat = self._chats.get(chat_id)
        if not chat or chat["user_id"] != user_id:
            return []
        doc_ids = [d_id for c_id, d_id, _ in self._chat_documents if c_id == chat_id]
        return [
            deepcopy(self._documents[d_id])
            for d_id in doc_ids
            if d_id in self._documents and self._documents[d_id]["user_id"] == user_id
        ]

    def save_message(
        self,
        chat_id: str,
        user_id: str,
        role: str,
        content: str,
        citations_json: list[dict[str, Any]] | None = None,
        graph_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        chat = self._chats.get(chat_id)
        if not chat or chat["user_id"] != user_id:
            raise PermissionError("Chat not found or not owned by user.")
        if role not in ("user", "assistant"):
            raise ValueError(f"Invalid message role: {role}")

        clean_content, clean_citations, clean_graph = self._sanitize_message_payload(
            content, citations_json, graph_payload
        )
        now = _utc_now_iso()
        msg = {
            "id": str(uuid.uuid4()),
            "chat_id": chat_id,
            "role": role,
            "content": clean_content,
            "citations_json": deepcopy(clean_citations),
            "graph_payload": deepcopy(clean_graph),
            "created_at": now,
        }
        self._messages.setdefault(chat_id, []).append(msg)
        chat["updated_at"] = now
        return deepcopy(msg)

    def load_chat_messages(self, chat_id: str, user_id: str) -> list[dict[str, Any]]:
        chat = self._chats.get(chat_id)
        if not chat or chat["user_id"] != user_id:
            return []
        return deepcopy(self._messages.get(chat_id, []))

    def delete_temporary_documents(self, user_id: str, document_ids: list[str]) -> list[str]:
        deleted: list[str] = []
        for doc_id in list(document_ids):
            doc = self._documents.get(doc_id)
            if doc and doc["user_id"] == user_id and not doc.get("is_demo_seed", False):
                if self.delete_user_document(user_id, doc_id):
                    deleted.append(doc_id)
        return deleted

    def delete_user_document(self, user_id: str, document_id: str) -> bool:
        doc = self._documents.get(document_id)
        if not doc or doc["user_id"] != user_id:
            return False
        self._blobs.pop(doc["storage_path"], None)
        del self._documents[document_id]
        self._chat_documents = [
            link for link in self._chat_documents if link[1] != document_id
        ]
        return True


class StorageRepository(_BaseQuotaMixin):
    """Production repository backed by Supabase Postgres and private Supabase Storage."""

    def __init__(self, client: Any | None = None, bucket: str | None = None) -> None:
        resolved_client = client if client is not None else get_supabase_client()
        if resolved_client is None:
            raise RuntimeError("Supabase is not configured.")
        self.client = resolved_client
        self.bucket = (
            bucket
            or get_config_value("SUPABASE_STORAGE_BUCKET", SUPABASE_STORAGE_BUCKET)
            or SUPABASE_STORAGE_BUCKET
        )

    def create_user(self, email: str, password_hash: str, role: str = "user") -> dict[str, Any]:
        resp = (
            self.client.table("users")
            .insert({"email": email.strip().lower(), "password_hash": password_hash, "role": role})
            .execute()
        )
        return dict(resp.data[0])

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        resp = (
            self.client.table("users")
            .select("*")
            .eq("email", email.strip().lower())
            .limit(1)
            .execute()
        )
        return dict(resp.data[0]) if resp.data else None

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        resp = self.client.table("users").select("*").eq("id", user_id).limit(1).execute()
        return dict(resp.data[0]) if resp.data else None

    def update_user_password(self, user_id: str, new_password_hash: str) -> bool:
        resp = (
            self.client.table("users")
            .update({"password_hash": new_password_hash})
            .eq("id", user_id)
            .execute()
        )
        return bool(resp.data)

    def delete_user(self, user_id: str) -> bool:
        docs = self.list_user_documents(user_id)
        paths = [d["storage_path"] for d in docs if d.get("storage_path")]
        if paths:
            try:
                self.client.storage.from_(self.bucket).remove(paths)
            except Exception:
                pass
        resp = self.client.table("users").delete().eq("id", user_id).execute()
        return bool(resp.data)

    def create_chat(self, user_id: str, title: str) -> dict[str, Any]:
        resp = (
            self.client.table("chats")
            .insert({"user_id": user_id, "title": sanitize_text(title).strip() or "New Chat"})
            .execute()
        )
        return dict(resp.data[0])

    def list_user_chats(self, user_id: str) -> list[dict[str, Any]]:
        resp = (
            self.client.table("chats")
            .select("*")
            .eq("user_id", user_id)
            .order("updated_at", desc=True)
            .execute()
        )
        return [dict(r) for r in (resp.data or [])]

    def rename_chat(self, chat_id: str, user_id: str, new_title: str) -> dict[str, Any] | None:
        resp = (
            self.client.table("chats")
            .update({"title": sanitize_text(new_title).strip(), "updated_at": _utc_now_iso()})
            .eq("id", chat_id)
            .eq("user_id", user_id)
            .execute()
        )
        return dict(resp.data[0]) if resp.data else None

    def delete_chat(self, chat_id: str, user_id: str) -> bool:
        resp = (
            self.client.table("chats")
            .delete()
            .eq("id", chat_id)
            .eq("user_id", user_id)
            .execute()
        )
        return bool(resp.data)

    def list_user_documents(self, user_id: str) -> list[dict[str, Any]]:
        resp = (
            self.client.table("documents")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )
        return [dict(r) for r in (resp.data or [])]

    def get_document_by_hash(self, user_id: str, file_hash: str) -> dict[str, Any] | None:
        resp = (
            self.client.table("documents")
            .select("*")
            .eq("user_id", user_id)
            .eq("file_hash", file_hash)
            .limit(1)
            .execute()
        )
        return dict(resp.data[0]) if resp.data else None

    def upload_pdf_document(
        self,
        user_id: str,
        file_name: str,
        pdf_bytes: bytes,
        role: str = "user",
        page_count: int = 0,
        chunk_count: int = 0,
        embedding_model: str = DEFAULT_EMBEDDING_MODEL,
        is_demo_seed: bool = False,
    ) -> dict[str, Any]:
        file_hash, size_bytes, storage_path, existing = self._prepare_upload_metadata(
            user_id=user_id,
            file_name=file_name,
            pdf_bytes=pdf_bytes,
            role=role,
            is_demo_seed=is_demo_seed,
        )
        if existing is not None:
            existing["deduplicated"] = True
            return existing

        try:
            self.client.storage.from_(self.bucket).upload(
                path=storage_path,
                file=pdf_bytes,
                file_options={"content-type": "application/pdf", "upsert": "false"},
            )
        except Exception:
            # Handle concurrent upload race if object already landed in Storage
            race_existing = self.get_document_by_hash(user_id, file_hash)
            if race_existing is not None:
                race_existing["deduplicated"] = True
                return race_existing
            raise

        clean_file_name = sanitize_text(file_name)
        try:
            resp = (
                self.client.table("documents")
                .insert(
                    {
                        "user_id": user_id,
                        "file_name": clean_file_name,
                        "file_hash": file_hash,
                        "storage_path": storage_path,
                        "size_bytes": size_bytes,
                        "page_count": page_count,
                        "chunk_count": chunk_count,
                        "embedding_model": sanitize_text(embedding_model),
                        "is_demo_seed": is_demo_seed,
                    }
                )
                .execute()
            )
            result = dict(resp.data[0])
            result["deduplicated"] = False
            return result
        except Exception:
            race_existing = self.get_document_by_hash(user_id, file_hash)
            if race_existing is not None:
                race_existing["deduplicated"] = True
                return race_existing
            raise

    def download_pdf_bytes(self, storage_path: str) -> bytes:
        return self.client.storage.from_(self.bucket).download(storage_path)

    def attach_document_to_chat(self, chat_id: str, document_id: str, user_id: str) -> dict[str, Any]:
        chat_resp = (
            self.client.table("chats")
            .select("id")
            .eq("id", chat_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not chat_resp.data:
            raise PermissionError("Chat not found or not owned by user.")

        doc_resp = (
            self.client.table("documents")
            .select("id")
            .eq("id", document_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not doc_resp.data:
            raise PermissionError("Document not found or not owned by user.")

        existing_links = self.list_chat_documents(chat_id, user_id)
        if any(doc["id"] == document_id for doc in existing_links):
            return {"chat_id": chat_id, "document_id": document_id}

        if len(existing_links) >= MAX_DOCS_PER_CHAT:
            raise QuotaExceededError(
                f"Each chat is limited to {MAX_DOCS_PER_CHAT} attached PDFs."
            )

        resp = (
            self.client.table("chat_documents")
            .upsert(
                {"chat_id": chat_id, "document_id": document_id},
                on_conflict="chat_id,document_id",
                ignore_duplicates=True,
            )
            .execute()
        )
        return dict(resp.data[0]) if resp.data else {"chat_id": chat_id, "document_id": document_id}

    def detach_document_from_chat(self, chat_id: str, document_id: str, user_id: str) -> bool:
        chat_resp = (
            self.client.table("chats")
            .select("id")
            .eq("id", chat_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not chat_resp.data:
            return False
        resp = (
            self.client.table("chat_documents")
            .delete()
            .eq("chat_id", chat_id)
            .eq("document_id", document_id)
            .execute()
        )
        return bool(resp.data)

    def list_chat_documents(self, chat_id: str, user_id: str) -> list[dict[str, Any]]:
        chat_resp = (
            self.client.table("chats")
            .select("id")
            .eq("id", chat_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not chat_resp.data:
            return []
        links = (
            self.client.table("chat_documents")
            .select("document_id")
            .eq("chat_id", chat_id)
            .execute()
        )
        doc_ids = [row["document_id"] for row in (links.data or [])]
        if not doc_ids:
            return []
        docs = (
            self.client.table("documents")
            .select("*")
            .eq("user_id", user_id)
            .in_("id", doc_ids)
            .execute()
        )
        return [dict(r) for r in (docs.data or [])]

    def save_message(
        self,
        chat_id: str,
        user_id: str,
        role: str,
        content: str,
        citations_json: list[dict[str, Any]] | None = None,
        graph_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        chat_resp = (
            self.client.table("chats")
            .select("id")
            .eq("id", chat_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not chat_resp.data:
            raise PermissionError("Chat not found or not owned by user.")
        if role not in ("user", "assistant"):
            raise ValueError(f"Invalid message role: {role}")

        clean_content, clean_citations, clean_graph = self._sanitize_message_payload(
            content, citations_json, graph_payload
        )
        resp = (
            self.client.table("messages")
            .insert(
                {
                    "chat_id": chat_id,
                    "role": role,
                    "content": clean_content,
                    "citations_json": clean_citations,
                    "graph_payload": clean_graph,
                }
            )
            .execute()
        )
        self.client.table("chats").update({"updated_at": _utc_now_iso()}).eq("id", chat_id).eq(
            "user_id", user_id
        ).execute()
        return dict(resp.data[0])

    def load_chat_messages(self, chat_id: str, user_id: str) -> list[dict[str, Any]]:
        chat_resp = (
            self.client.table("chats")
            .select("id")
            .eq("id", chat_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not chat_resp.data:
            return []
        resp = (
            self.client.table("messages")
            .select("*")
            .eq("chat_id", chat_id)
            .order("created_at", desc=False)
            .execute()
        )
        return [dict(r) for r in (resp.data or [])]

    def delete_temporary_documents(self, user_id: str, document_ids: list[str]) -> list[str]:
        if not document_ids:
            return []
        docs_resp = (
            self.client.table("documents")
            .select("id,storage_path,is_demo_seed")
            .eq("user_id", user_id)
            .in_("id", document_ids)
            .eq("is_demo_seed", False)
            .execute()
        )
        targets = docs_resp.data or []
        if not targets:
            return []
        storage_paths = [row["storage_path"] for row in targets if row.get("storage_path")]
        target_ids = [row["id"] for row in targets]
        if storage_paths:
            self.client.storage.from_(self.bucket).remove(storage_paths)
        self.client.table("documents").delete().eq("user_id", user_id).in_("id", target_ids).execute()
        return target_ids

    def delete_user_document(self, user_id: str, document_id: str) -> bool:
        resp = (
            self.client.table("documents")
            .select("id,storage_path")
            .eq("id", document_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not resp.data:
            return False
        doc = dict(resp.data[0])
        if doc.get("storage_path"):
            try:
                self.client.storage.from_(self.bucket).remove([doc["storage_path"]])
            except Exception:
                pass
        self.client.table("documents").delete().eq("id", document_id).eq("user_id", user_id).execute()
        return True
