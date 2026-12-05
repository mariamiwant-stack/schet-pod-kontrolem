# FILE: tests/test_invoices.py
# PURPOSE: Тесты создания счёта.
# INPUT: фикстуры
# OUTPUT: pytest-результат
# DEPENDS: app.services.invoices, app.mcp.client
# ACCEPTANCE: счёт создаётся, срок не превышает 30 дней
# TODO-VERIFY: нет

from datetime import UTC, datetime

import pytest

from app.domain.errors import MCPError
from app.domain.models import Order
from app.mcp.client import FakeMCPClient
from app.services.invoices import (
    build_invoice_payload,
    create_invoice,
)


@pytest.mark.asyncio
async def test_invoice_created(tenant, order):
    mcp = FakeMCPClient()
    invoice = await create_invoice(order, tenant, mcp)
    assert invoice.invoice_id.startswith("inv-")
    assert invoice.status.value == "pending"
    assert invoice.expires_at.tzinfo is not None
    days = (invoice.expires_at - datetime.now(UTC)).days
    assert 0 < days <= 30
    assert order.order_id in invoice.description


@pytest.mark.asyncio
async def test_invoice_expires_at_most_30_days(tenant, order):
    payload = build_invoice_payload(order, tenant, due_days=60)
    parsed = datetime.fromisoformat(payload["expires_at"])
    assert (parsed - datetime.now(UTC)).days <= 30


@pytest.mark.asyncio
async def test_invoice_rejects_zero_amount(tenant):
    order = Order(order_id="x", tenant_id="test", client="К", amount="0.00",
                  currency="RUB", period="2026-12", status="new")
    with pytest.raises(MCPError):
        await create_invoice(order, tenant, FakeMCPClient())