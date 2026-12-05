"""Auth-зависимости: admin bearer/session и tenant API-ключи."""

import hashlib
import hmac
import secrets
from typing import Any

from fastapi import HTTPException, Request

from app.settings import get_settings
from app.storage.db import get_connection
from app.storage.repositories import TenantKeyRepository


def hash_key(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def compare(value: str, expected: str) -> bool:
    return bool(value) and bool(expected) and hmac.compare_digest(value, expected)


def bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return ""


def require_admin_api(request: Request) -> str:
    settings = get_settings()
    token = bearer_token(request)
    if not compare(token, settings.admin_api_token):
        raise HTTPException(status_code=401, detail="Требуется admin bearer")
    return "api"


def _check_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    session = getattr(request, "session", {})
    expected = session.get("csrf", "")
    provided = request.headers.get("x-csrf-token", "")
    if not compare(provided, expected):
        raise HTTPException(status_code=403, detail="CSRF token неверен")


def require_admin_session(request: Request) -> str:
    session = getattr(request, "session", {})
    if not session.get("admin"):
        raise HTTPException(status_code=401, detail="Требуется вход администратора")
    _check_csrf(request)
    return "session"


def require_admin(request: Request) -> str:
    settings = get_settings()
    token = bearer_token(request)
    if compare(token, settings.admin_api_token):
        return "api"
    session = getattr(request, "session", {})
    if session.get("admin"):
        _check_csrf(request)
        return "session"
    raise HTTPException(status_code=401, detail="Требуется администратор")


def require_tenant_api(request: Request) -> str:
    token = bearer_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Требуется tenant bearer")
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        row: dict[str, Any] | None = TenantKeyRepository(conn).find_active_by_hash(
            hash_key(token)
        )
        if row is None:
            raise HTTPException(status_code=401, detail="Неверный tenant-ключ")
        TenantKeyRepository(conn).touch(row["id"])
        request.state.tenant_id = row["tenant_id"]
        return str(row["tenant_id"])
    finally:
        conn.close()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)
