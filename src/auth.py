"""
Authentication & Session Management Module for Vidya (Phase 06).

Implements Argon2id password hashing, HS256 JWT issuance/verification,
HttpOnly cookie header formatting/reading, and Guest/Demo account workflows.
Never logs raw passwords or JWT tokens and never reads/writes st.query_params.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
import re
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt

from src.config import (
    AUTH_COOKIE_NAME,
    AUTH_COOKIE_SECURE,
    DEMO_GUEST_EMAIL,
    DEMO_SEED_PDF_PATH,
    GUEST_MAX_PDF_SIZE_BYTES,
    GUEST_MAX_PDF_SIZE_MB,
    GUEST_MAX_TEMP_DOCS,
    JWT_ALGORITHM,
    JWT_SECRET_KEY,
    JWT_TTL_HOURS,
    get_config_value,
)


class AuthError(ValueError):
    """Raised when authentication, registration, or token validation fails."""


class EmailNotFoundError(AuthError):
    """Raised when sign-in is attempted for an unregistered email address."""


class QuotaExceededError(ValueError):
    """Raised when an upload or attachment exceeds user, guest, or chat quotas."""


_PASSWORD_HASHER = PasswordHasher()

_EMAIL_LOCAL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}$")
_EMAIL_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_EMAIL_TLD_RE = re.compile(r"^[a-z]{2,24}$")

_DOMAIN_TYPO_SUGGESTIONS: dict[str, str] = {
    "gmial.com": "gmail.com",
    "gamil.com": "gmail.com",
    "gnail.com": "gmail.com",
    "gmal.com": "gmail.com",
    "gmai.com": "gmail.com",
    "gmail.con": "gmail.com",
    "gmail.co": "gmail.com",
    "hotnail.com": "hotmail.com",
    "hotmial.com": "hotmail.com",
    "hotmal.com": "hotmail.com",
    "hotmail.con": "hotmail.com",
    "yaho.com": "yahoo.com",
    "yahooo.com": "yahoo.com",
    "yahoo.con": "yahoo.com",
    "outlok.com": "outlook.com",
    "outloo.com": "outlook.com",
    "outlook.con": "outlook.com",
    "icloud.con": "icloud.com",
    "icoud.com": "icloud.com",
    "protonmal.com": "protonmail.com",
    "protonmail.con": "protonmail.com",
}


def validate_email_syntax(email: str) -> str:
    """Validate email syntax and flag common domain typos offline (zero network latency)."""
    normalized = (email or "").strip().lower()
    if not normalized or any(ch.isspace() for ch in normalized) or normalized.count("@") != 1:
        raise AuthError("Please enter a valid email address (e.g., name@domain.com).")

    local, domain = normalized.split("@", 1)
    if (
        not local
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or not _EMAIL_LOCAL_RE.match(local)
    ):
        raise AuthError("Please enter a valid email address (invalid username before '@').")

    if (
        not domain
        or len(domain) > 253
        or "." not in domain
        or domain.startswith(".")
        or domain.endswith(".")
        or ".." in domain
    ):
        raise AuthError("Please enter a valid email domain (e.g., name@domain.com).")

    labels = domain.split(".")
    if any(not _EMAIL_LABEL_RE.match(lbl) for lbl in labels) or not _EMAIL_TLD_RE.match(labels[-1]):
        raise AuthError("Please enter a valid email domain (e.g., name@domain.com).")

    if domain in _DOMAIN_TYPO_SUGGESTIONS:
        suggestion = _DOMAIN_TYPO_SUGGESTIONS[domain]
        raise AuthError(f"Email domain '{domain}' looks like a typo. Did you mean '{suggestion}'?")

    return normalized


def _sanitize_user(user: dict[str, Any]) -> dict[str, Any]:
    """Strip sensitive credential hashes before returning user records to callers."""
    return {k: v for k, v in user.items() if k != "password_hash"}


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if not isinstance(password, str) or not password:
        raise AuthError("Password must not be empty.")
    return _PASSWORD_HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against an Argon2id PHC hash string."""
    if not password_hash or not password:
        return False
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def _resolve_jwt_secret(secret: str | None = None) -> str:
    candidate = (
        secret if secret is not None else get_config_value("JWT_SECRET_KEY", JWT_SECRET_KEY)
    ).strip()
    if not candidate or candidate.startswith("your_"):
        raise AuthError("JWT_SECRET_KEY is not configured.")
    return candidate


def _resolve_jwt_ttl_hours(ttl_hours: int | None = None) -> int:
    if ttl_hours is not None:
        return ttl_hours
    raw_ttl = get_config_value("JWT_TTL_HOURS", str(JWT_TTL_HOURS))
    try:
        return int(raw_ttl)
    except (TypeError, ValueError):
        return JWT_TTL_HOURS


def _resolve_cookie_secure(secure: bool | None = None) -> bool:
    if secure is not None:
        return secure
    raw_secure = get_config_value("AUTH_COOKIE_SECURE", "")
    if raw_secure:
        return raw_secure.lower() in {"1", "true", "yes"}
    return AUTH_COOKIE_SECURE


def create_access_token(
    user_id: str,
    email: str,
    role: str = "user",
    secret: str | None = None,
    ttl_hours: int | None = None,
) -> str:
    """Create a signed HS256 JWT containing user_id, email, and role."""
    signing_secret = _resolve_jwt_secret(secret)
    effective_ttl = _resolve_jwt_ttl_hours(ttl_hours)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "user_id": str(user_id),
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + timedelta(hours=effective_ttl),
    }
    token = jwt.encode(payload, signing_secret, algorithm=JWT_ALGORITHM)
    return token if isinstance(token, str) else token.decode("utf-8")


def decode_access_token(token: str, secret: str | None = None) -> dict[str, Any] | None:
    """Verify and decode an HS256 JWT. Returns None if expired, tampered, or invalid."""
    if not token or not isinstance(token, str):
        return None
    try:
        signing_secret = _resolve_jwt_secret(secret)
        payload = jwt.decode(token, signing_secret, algorithms=[JWT_ALGORITHM])
        return dict(payload)
    except (AuthError, jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def build_session_cookie_header(
    token: str,
    max_age_seconds: int | None = None,
    secure: bool | None = None,
) -> str:
    """Format an HttpOnly, SameSite=Lax Set-Cookie value for vidya_session."""
    cookie = SimpleCookie()
    cookie[AUTH_COOKIE_NAME] = token
    morsel = cookie[AUTH_COOKIE_NAME]
    morsel["httponly"] = True
    morsel["path"] = "/"
    morsel["samesite"] = "Lax"
    morsel["max-age"] = max_age_seconds if max_age_seconds is not None else _resolve_jwt_ttl_hours() * 3600
    if _resolve_cookie_secure(secure):
        morsel["secure"] = True
    return morsel.OutputString()


def build_logout_cookie_header(secure: bool | None = None) -> str:
    """Format an expired HttpOnly Set-Cookie value to clear vidya_session."""
    cookie = SimpleCookie()
    cookie[AUTH_COOKIE_NAME] = ""
    morsel = cookie[AUTH_COOKIE_NAME]
    morsel["httponly"] = True
    morsel["path"] = "/"
    morsel["samesite"] = "Lax"
    morsel["max-age"] = 0
    morsel["expires"] = "Thu, 01 Jan 1970 00:00:00 GMT"
    if _resolve_cookie_secure(secure):
        morsel["secure"] = True
    return morsel.OutputString()


def read_session_token_from_cookies(cookies: Mapping[str, str] | None) -> str | None:
    """Read the session JWT from an incoming cookie mapping (e.g. st.context.cookies)."""
    if not cookies:
        return None
    raw = cookies.get(AUTH_COOKIE_NAME)
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    return cleaned or None


def validate_guest_upload_quota(size_bytes: int, current_temp_count: int) -> None:
    """Enforce exact-byte 5 MB and 1 temporary PDF limits for Guest/Demo sessions."""
    if size_bytes <= 0:
        raise QuotaExceededError("Uploaded PDF must not be empty.")
    if size_bytes > GUEST_MAX_PDF_SIZE_BYTES:
        raise QuotaExceededError(
            f"Guest uploads are limited to {GUEST_MAX_PDF_SIZE_MB} MB "
            f"({GUEST_MAX_PDF_SIZE_BYTES} bytes) per PDF."
        )
    if current_temp_count >= GUEST_MAX_TEMP_DOCS:
        raise QuotaExceededError(
            f"Guest accounts are limited to {GUEST_MAX_TEMP_DOCS} temporary PDF per session."
        )


def register_user(repo: Any, email: str, password: str) -> dict[str, Any]:
    """Register a new user with an Argon2id password hash."""
    normalized_email = validate_email_syntax(email)
    if repo.get_user_by_email(normalized_email):
        raise AuthError("An account with this email already exists.")
    pw_hash = hash_password(password)
    created = repo.create_user(email=normalized_email, password_hash=pw_hash, role="user")
    return _sanitize_user(created)


def authenticate_user(repo: Any, email: str, password: str) -> dict[str, Any]:
    """Authenticate an existing user by email and Argon2id password verification."""
    raw_email = (email or "").strip().lower()
    if not raw_email or not password:
        raise AuthError("Please enter both email and password.")
    normalized_email = validate_email_syntax(raw_email)
    user = repo.get_user_by_email(normalized_email)
    if not user:
        raise EmailNotFoundError("Email not found.")
    if not verify_password(user.get("password_hash", ""), password):
        raise AuthError("Incorrect password.")
    return _sanitize_user(user)


def login_guest_demo(repo: Any) -> dict[str, Any]:
    """Sign into the pre-seeded Guest/Demo account (role='guest')."""
    guest_email = (get_config_value("DEMO_GUEST_EMAIL", DEMO_GUEST_EMAIL) or DEMO_GUEST_EMAIL).strip().lower()
    user = repo.get_user_by_email(guest_email)
    if not user:
        pw_hash = hash_password("guest-demo-session-only")
        user = repo.create_user(email=guest_email, password_hash=pw_hash, role="guest")

    user_id = user["id"]
    existing_docs = repo.list_user_documents(user_id)
    seed_doc = next((d for d in existing_docs if d.get("is_demo_seed")), None)
    if seed_doc is None and hasattr(repo, "upload_pdf_document"):
        seed_bytes = (
            DEMO_SEED_PDF_PATH.read_bytes()
            if DEMO_SEED_PDF_PATH.exists()
            else b"%PDF-1.4\n% Partially Hybrid PQC Auth Demo Seed\n"
        )
        seed_doc = repo.upload_pdf_document(
            user_id=user_id,
            file_name="Partially_Hybrid_PQC_Auth.pdf",
            pdf_bytes=seed_bytes,
            role="guest",
            is_demo_seed=True,
        )

    existing_chats = repo.list_user_chats(user_id)
    if not existing_chats:
        starter_chat = repo.create_chat(user_id=user_id, title="PQC Research Demo")
        if seed_doc is not None:
            repo.attach_document_to_chat(
                chat_id=starter_chat["id"],
                document_id=seed_doc["id"],
                user_id=user_id,
            )

    return _sanitize_user(user)


def logout_guest_session(
    repo: Any,
    user_id: str,
    temp_doc_ids: list[str],
    vector_delete_fn: Callable[[list[str]], Any] | None = None,
) -> int:
    """Purge only session-scoped temporary Guest uploads, preserving seeded demo PDFs."""
    if not temp_doc_ids:
        return 0
    deleted_ids = repo.delete_temporary_documents(user_id=user_id, document_ids=temp_doc_ids)
    if deleted_ids and vector_delete_fn is not None:
        vector_delete_fn(deleted_ids)
    return len(deleted_ids)


def change_user_password(
    repo: Any,
    user_id: str,
    current_password: str,
    new_password: str,
) -> bool:
    """Verify current Argon2id password and update to new Argon2id hash."""
    user = repo.get_user_by_id(user_id)
    if not user:
        raise AuthError("User account not found.")
    if user.get("role") == "guest":
        raise AuthError("Guest Demo accounts cannot change passwords.")
    if not verify_password(user.get("password_hash", ""), current_password):
        raise AuthError("Current password is incorrect.")
    if not new_password or len(new_password) < 6:
        raise AuthError("New password must be at least 6 characters.")
    new_hash = hash_password(new_password)
    return bool(repo.update_user_password(user_id, new_hash))


def delete_user_account(
    repo: Any,
    user_id: str,
    vector_delete_fn: Callable[[list[str]], Any] | None = None,
) -> bool:
    """Delete user account, owned documents/chats, and associated vector chunks."""
    docs = repo.list_user_documents(user_id) if hasattr(repo, "list_user_documents") else []
    doc_ids = [d["id"] for d in docs if d.get("id")]
    if doc_ids and vector_delete_fn is not None:
        vector_delete_fn(doc_ids)
    return bool(repo.delete_user(user_id))
