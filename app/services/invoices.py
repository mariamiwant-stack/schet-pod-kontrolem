# FILE: app/services/invoices.py
# PURPOSE: Создание и ведение счетов.
# INPUT: заказ, конфиг тенанта
# OUTPUT: созданный счёт, обновлённый статус
# DEPENDS: app.mcp.client, app.domain.models, app.storage
# ACCEPTANCE: счёт создаётся из заказа, срок не больше 30 дней
# TODO-VERIFY: нет — «счёт оплачивается только полностью» подтверждено документацией

from datetime import UTC, datetime, timedelta
from typing import Any

from app.domain.enums import InvoiceStatus, OrderStatus
from app.domain.errors import MCPError
from app.domain.models import Invoice, Order


def _amount_dict(amount: str, currency: str) -> dict[str, str]:
    value = str(float(amount)) if "." not in amount else amount
    return {"value": value, "currency": currency}


def build_invoice_payload(
    order: Order,
    tenant: dict[str, Any],
    due_days: int | None = None,
    cart_description: str | None = None,
) -> dict[str, Any]:
    terms = due_days if due_days is not None else int(tenant.get("terms_days", 30))
    terms = min(max(terms, 1), 30)
    expires_at = (datetime.now(UTC) + timedelta(days=terms)).strftime("%Y-%m-%dT%H:%M:%SZ")
    desc = cart_description or f"Заказ {order.order_id} ({order.period})"
    payload = {
        "amount": _amount_dict(order.amount, order.currency),
        "expires_at": expires_at,
        "cart": [
            {
                "description": desc[:128],
                "price": _amount_dict(order.amount, order.currency),
                "quantity": 1,
            }
        ],
        "description": desc[:128],
    }
    gateway_id = tenant.get("gateway_id")
    if gateway_id:
        payload["gateway_id"] = gateway_id
    return payload


async def create_invoice(
    order: Order, tenant: dict[str, Any], mcp, due_days: int | None = None
) -> Invoice:
    if order.amount is None or float(order.amount) <= 0:
        raise MCPError("нельзя выставить счёт на нулевую или отрицательную сумму")
    payload = build_invoice_payload(order, tenant, due_days=due_days)
    data = await mcp.create_invoice(payload)
    invoice = Invoice(
        invoice_id=data["id"],
        tenant_id=order.tenant_id,
        amount=str(data["amount"]["value"]),
        currency=data["amount"]["currency"],
        status=InvoiceStatus(data["status"]),
        description=payload["description"],
        expires_at=datetime.fromisoformat(
            data.get("expires_at", payload["expires_at"])
        ),
        order_id=order.order_id,
        url=data.get("url"),
        recipient_tenant_id=order.recipient_tenant_id,
    )
    return invoice


async def refresh_invoice(invoice_id: str, mcp, tenant_id: str = "") -> Invoice:
    data = await mcp.get_invoice(invoice_id)
    payment_id = None
    if data.get("payment_details") and data["payment_details"].get("id"):
        payment_id = data["payment_details"]["id"]
    return Invoice(
        invoice_id=data["id"],
        tenant_id=tenant_id,
        amount=str(data["amount"]["value"]),
        currency=data["amount"]["currency"],
        status=InvoiceStatus(data["status"]),
        description=data.get("description") or "",
        expires_at=datetime.fromisoformat(
            data.get("expires_at", "")
        ) if data.get("expires_at") else datetime.now(UTC),
        url=data.get("url"),
        payment_id=payment_id,
    )


async def reissue_expired(invoice: Invoice, order: Order, tenant: dict[str, Any], mcp) -> Invoice:
    if invoice.expires_at > datetime.now(UTC):
        return invoice
    payload = build_invoice_payload(order, tenant, due_days=int(tenant.get("terms_days", 30)))
    data = await mcp.create_invoice(payload)
    new_invoice = Invoice(
        invoice_id=data["id"],
        tenant_id=order.tenant_id,
        amount=str(data["amount"]["value"]),
        currency=data["amount"]["currency"],
        status=InvoiceStatus(data["status"]),
        description=payload["description"],
        expires_at=datetime.fromisoformat(
            data.get("expires_at", payload["expires_at"])
        ),
        order_id=order.order_id,
        url=data.get("url"),
    )
    return new_invoice


def apply_status_to_order(order: Order, invoice: Invoice) -> Order:
    if invoice.status is InvoiceStatus.SUCCEEDED:
        order.status = OrderStatus.PAID
        order.invoice_id = invoice.invoice_id
    elif invoice.status is InvoiceStatus.CANCELED:
        order.status = OrderStatus.OVERDUE
    else:
        order.status = OrderStatus.INVOICED
    return order