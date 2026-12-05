"""Tenant API: доступ по tenant-ключу, без доверия tenant_id из тела."""

from typing import Any

from fastapi import APIRouter, Depends, Header, Request

from app.api.routes_demo import _context, _mcp_for
from app.config import TenantRegistry
from app.domain.labels import match_decision_label
from app.llm.tenant import provider_for_tenant
from app.security.auth import require_tenant_api
from app.services.demo import (
    create_invoice_from_text,
    invoice_dict,
    order_dict,
    payment_dict,
    sync_payments,
)
from app.settings import get_settings
from app.storage.db import get_connection
from app.storage.repositories import (
    InvoiceRepository,
    MatchRepository,
    OrderRepository,
    PaymentRepository,
)

router = APIRouter(prefix="/api/tenant")


def _incoming(conn, tenant_id: str, registry: TenantRegistry) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT invoice_id FROM invoices
           WHERE recipient_tenant_id = ? AND tenant_id != ?""",
        (tenant_id, tenant_id),
    ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        inv = InvoiceRepository(conn).get(row["invoice_id"])
        if not inv.order_id:
            continue
        order = OrderRepository(conn).get(inv.order_id)
        item = invoice_dict(inv)
        item["client"] = order.client
        item["from_tenant_id"] = inv.tenant_id
        item["from_tenant_name"] = (
            registry.get(inv.tenant_id).get("display_name") or inv.tenant_id
        )
        result.append(item)
    return result


@router.get("/state")
async def tenant_state(
    tenant_id: str = Depends(require_tenant_api),
) -> dict[str, Any]:
    settings = get_settings()
    registry = TenantRegistry(settings.config_dir)
    conn = get_connection(settings.db_path)
    try:
        orders = OrderRepository(conn).list_by_tenant(tenant_id)
        invoices = [
            i for i in InvoiceRepository(conn).list_all() if i.tenant_id == tenant_id
        ]
        matches = MatchRepository(conn).list_all(tenant_id)
        for match in matches:
            match["decision_label"] = match_decision_label(str(match.get("decision", "")))
        return {
            "ok": True,
            "orders": [order_dict(o) for o in orders],
            "invoices": [invoice_dict(i) for i in invoices],
            "incoming": _incoming(conn, tenant_id, registry),
            "payments": [
                payment_dict(p) for p in PaymentRepository(conn).list_all(tenant_id)
            ],
            "matches": matches,
        }
    finally:
        conn.close()


@router.post("/invoices")
async def tenant_create_invoice(
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    tenant_id: str = Depends(require_tenant_api),
) -> dict[str, Any]:
    body = await request.json()
    text = (body.get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "Пустой текст"}
    recipient_tenant_id = (body.get("recipient_tenant_id") or "").strip() or None
    settings, _, tenant = _context(tenant_id)
    mcp = _mcp_for(settings, tenant)
    conn = get_connection(settings.db_path)
    try:
        provider, model = provider_for_tenant(settings, conn, tenant_id)
        return await create_invoice_from_text(
            text,
            tenant_id,
            tenant,
            provider,
            model,
            mcp,
            conn,
            recipient_tenant_id=recipient_tenant_id,
            idempotency_key=idempotency_key,
        )
    finally:
        conn.close()
        await mcp.aclose()


@router.post("/sync")
async def tenant_sync(
    tenant_id: str = Depends(require_tenant_api),
) -> dict[str, Any]:
    settings, _, tenant = _context(tenant_id)
    mcp = _mcp_for(settings, tenant)
    conn = get_connection(settings.db_path)
    try:
        return await sync_payments(tenant_id, tenant, mcp, conn)
    finally:
        conn.close()
        await mcp.aclose()
