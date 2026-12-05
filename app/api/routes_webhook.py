# FILE: app/api/routes_webhook.py
# PURPOSE: Приём уведомлений ЮKassa: IP allowlist, идемпотентность, проверка через MCP.
# INPUT: событие вебхука
# OUTPUT: подтверждение 200
# DEPENDS: fastapi, app.storage, app.mcp.client
# ACCEPTANCE: подделка без allowlist отклоняется; повтор не меняет состояние.

import hashlib
import ipaddress
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.config import TenantRegistry
from app.domain.enums import InvoiceStatus
from app.domain.errors import ConfigError
from app.mcp.client import MCPClient
from app.settings import get_settings
from app.storage.db import get_connection
from app.storage.repositories import (
    AuditRepository,
    InvoiceRepository,
    OrderRepository,
    WebhookEventRepository,
)

logger = logging.getLogger("webhook")

router = APIRouter()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else ""


def _ip_allowed(ip: str, allowlist: str, app_env: str) -> bool:
    if not allowlist.strip():
        return app_env != "production"
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for part in allowlist.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if address in ipaddress.ip_network(part, strict=False):
                return True
        except ValueError:
            continue
    return False


def _token_for(settings, tenant: dict[str, Any]) -> str:
    ref = tenant.get("credentials", {}).get("mcp_token_ref", "env:MCP_TOKEN")
    if not ref.startswith("env:"):
        return ""
    return getattr(settings, ref[4:].lower(), "") or ""


def _event_id(event: str, object_id: str, status: str) -> str:
    raw = f"{event}:{object_id}:{status}".encode()
    return hashlib.sha256(raw).hexdigest()


@router.post("/webhook/yookassa")
async def yookassa_webhook(request: Request) -> dict[str, Any]:
    settings = get_settings()
    ip = _client_ip(request)
    if not _ip_allowed(ip, settings.webhook_ip_allowlist, settings.app_env):
        raise HTTPException(status_code=403, detail="IP не разрешён")
    try:
        body = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректный JSON") from exc
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Ожидается объект")

    event = str(body.get("event", ""))
    obj = body.get("object") or {}
    if not isinstance(obj, dict):
        obj = {}
    object_id = str(obj.get("id", ""))
    status = str(obj.get("status", ""))
    event_id = _event_id(event, object_id, status)

    conn = get_connection(settings.db_path)
    try:
        events = WebhookEventRepository(conn)
        if events.seen(event_id):
            return {"ok": True, "duplicate": True}

        AuditRepository(conn).log(
            "system", f"webhook:{event}", f"{object_id}:{status}"[:500]
        )

        if event == "payment.succeeded" and object_id:
            invoice_id = str((obj.get("metadata") or {}).get("invoice_id", ""))
            if invoice_id:
                invoice_repo = InvoiceRepository(conn)
                try:
                    invoice = invoice_repo.get(invoice_id)
                except Exception:  # noqa: BLE001
                    invoice = None
                if invoice is not None:
                    try:
                        tenant = TenantRegistry(settings.config_dir).get(invoice.tenant_id)
                        token = _token_for(settings, tenant)
                    except ConfigError:
                        token = ""
                    if token:
                        mcp = MCPClient(settings.mcp_base_url, token)
                        try:
                            data = await mcp.get_invoice(invoice_id)
                        finally:
                            await mcp.aclose()
                        amount = str((data.get("amount") or {}).get("value", ""))
                        if (
                            data.get("status") == "succeeded"
                            and amount == invoice.amount
                        ):
                            invoice.status = InvoiceStatus.SUCCEEDED
                            invoice.payment_id = object_id
                            invoice_repo.upsert(invoice)
                            if invoice.order_id:
                                OrderRepository(conn).mark_paid(
                                    invoice.order_id, object_id
                                )

        events.mark(event_id, "processed")
        return {"ok": True}
    finally:
        conn.close()
