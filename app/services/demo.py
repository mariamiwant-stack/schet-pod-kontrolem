# FILE: app/services/demo.py
# PURPOSE: Демо-сценарий: текст → счёт через MCP → реестр; синхронизация платежей.
# INPUT: текст, тенант, провайдер LLM, MCP-клиент, соединение с БД
# OUTPUT: созданный счёт или результат сверки
# DEPENDS: app.llm.service, app.services.invoices, app.services.matching
# ACCEPTANCE: счёт создаётся, заказ и счёт сохраняются, платежи сверяются
# TODO-VERIFY: нет — проверено на тестовом магазине

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from app.domain.enums import InvoiceStatus, OrderStatus, PaymentStatus
from app.domain.labels import (
    invoice_status_label,
    order_status_label,
    payment_status_label,
)
from app.domain.models import Invoice, Order, Payment
from app.llm.provider import Provider
from app.llm.service import parse_order_text
from app.services.invoices import create_invoice
from app.services.matching import decide, match_payment, split_payment
from app.services.payments import list_payments
from app.storage.repositories import (
    IdempotencyRepository,
    InvoiceRepository,
    MatchRepository,
    OrderRepository,
    PaymentRepository,
)


def _order_id() -> str:
    return f"A-{uuid4().hex[:6].upper()}"


def _period(parsed_period: str | None) -> str:
    return parsed_period or datetime.now(UTC).strftime("%Y-%m")


def order_dict(order: Order) -> dict[str, Any]:
    return {
        "order_id": order.order_id,
        "tenant_id": order.tenant_id,
        "client": order.client,
        "amount": order.amount,
        "currency": order.currency,
        "period": order.period,
        "status": order.status.value,
        "status_label": order_status_label(order.status.value),
        "invoice_id": order.invoice_id,
        "recipient_tenant_id": order.recipient_tenant_id,
    }


def invoice_dict(invoice: Invoice) -> dict[str, Any]:
    return {
        "invoice_id": invoice.invoice_id,
        "tenant_id": invoice.tenant_id,
        "order_id": invoice.order_id,
        "amount": invoice.amount,
        "currency": invoice.currency,
        "status": invoice.status.value,
        "status_label": invoice_status_label(invoice.status.value),
        "description": invoice.description,
        "expires_at": invoice.expires_at.isoformat(),
        "url": invoice.url,
        "payment_id": invoice.payment_id,
        "recipient_tenant_id": invoice.recipient_tenant_id,
    }


def payment_dict(payment: Payment) -> dict[str, Any]:
    return {
        "payment_id": payment.payment_id,
        "amount": payment.amount,
        "currency": payment.currency,
        "status": payment.status.value,
        "status_label": payment_status_label(payment.status.value),
        "description": payment.description,
        "created_at": payment.created_at.isoformat(),
        "payment_method": payment.payment_method,
    }


async def create_invoice_from_text(
    text: str,
    tenant_id: str,
    tenant: dict[str, Any],
    provider: Provider,
    model: str,
    mcp,
    conn,
    recipient_tenant_id: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    idem_repo = IdempotencyRepository(conn)
    if idempotency_key:
        existing = idem_repo.get(tenant_id, idempotency_key)
        if existing and existing.get("order_id") and existing.get("invoice_id"):
            order = OrderRepository(conn).get(existing["order_id"])
            invoice = InvoiceRepository(conn).get(existing["invoice_id"])
            return {
                "ok": True,
                "idempotent": True,
                "order": order_dict(order),
                "invoice": invoice_dict(invoice),
            }

    parsed, llm_result = await parse_order_text(text, provider, model)
    missing = sorted({m for m in parsed.missing if m in {"client", "amount"}})
    if not parsed.client and "client" not in missing:
        missing.append("client")
    if not parsed.amount and "amount" not in missing:
        missing.append("amount")
    if missing:
        return {
            "ok": False,
            "missing": missing,
            "parsed": parsed.model_dump(),
            "llm_text": llm_result.text,
            "tokens": {"in": llm_result.tokens_in, "out": llm_result.tokens_out},
        }

    amount = parsed.amount if isinstance(parsed.amount, str) else "0.00"
    terms = parsed.terms_days if isinstance(parsed.terms_days, int) else None
    order = Order(
        order_id=_order_id(),
        tenant_id=tenant_id,
        client=parsed.client or "",
        amount=amount,
        currency=parsed.currency,
        period=_period(parsed.period),
        status=OrderStatus.NEW,
        recipient_tenant_id=recipient_tenant_id,
    )
    invoice = await create_invoice(order, tenant, mcp, due_days=terms)
    order.invoice_id = invoice.invoice_id
    order.status = OrderStatus.INVOICED

    OrderRepository(conn).add(order)
    InvoiceRepository(conn).upsert(invoice)
    if idempotency_key:
        idem_repo.create(tenant_id, idempotency_key, order.order_id, invoice.invoice_id)

    return {
        "ok": True,
        "order": order_dict(order),
        "invoice": invoice_dict(invoice),
        "parsed": parsed.model_dump(),
        "tokens": {"in": llm_result.tokens_in, "out": llm_result.tokens_out},
    }


async def sync_payments(
    tenant_id: str,
    tenant: dict[str, Any],
    mcp,
    conn,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    payments = await list_payments(now - timedelta(days=30), now, mcp, tenant_id)
    payment_repo = PaymentRepository(conn)
    for payment in payments:
        payment_repo.upsert(payment)

    invoice_repo = InvoiceRepository(conn)
    match_repo = MatchRepository(conn)
    order_repo = OrderRepository(conn)
    open_invoices = invoice_repo.list_open(tenant_id)
    processed: list[dict[str, Any]] = []

    for payment in payments:
        if payment.status is not PaymentStatus.SUCCEEDED:
            continue
        if match_repo.exists_for_payment(payment.payment_id, tenant_id):
            continue
        hypotheses = match_payment(payment, open_invoices)
        if not hypotheses:
            hypotheses = split_payment(payment, open_invoices)
        decision = decide(
            hypotheses, tenant.get("matching", {}).get("min_confidence", 0.85)
        )
        for hypothesis in hypotheses:
            match_repo.create(
                payment.payment_id,
                hypothesis.invoice_id,
                hypothesis.confidence,
                decision.value,
                tenant_id=tenant_id,
            )
        if decision.value == "auto":
            for hypothesis in hypotheses:
                invoice = invoice_repo.get(hypothesis.invoice_id)
                invoice.status = InvoiceStatus.SUCCEEDED
                invoice.payment_id = payment.payment_id
                invoice_repo.upsert(invoice)
                if invoice.order_id:
                    order_repo.mark_paid(invoice.order_id, payment.payment_id)
        processed.append(
            {
                "payment_id": payment.payment_id,
                "decision": decision.value,
                "invoices": [h.invoice_id for h in hypotheses],
            }
        )

    return {
        "ok": True,
        "fetched": len(payments),
        "processed": processed,
        "matches": match_repo.list_all(tenant_id),
    }
