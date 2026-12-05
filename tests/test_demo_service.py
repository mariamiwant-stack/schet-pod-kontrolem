import pytest

from app.llm.provider import StubProvider
from app.mcp.client import FakeMCPClient
from app.services.demo import create_invoice_from_text
from app.storage.repositories import InvoiceRepository, OrderRepository


@pytest.mark.asyncio
async def test_create_invoice_from_text(db_conn, tenant) -> None:
    provider = StubProvider(
        '{"client":"Ромашка","amount":"40000","currency":"RUB",'
        '"period":"декабрь","terms_days":10,"items":[],"missing":[]}'
    )
    result = await create_invoice_from_text(
        "Выставь счёт Ромашке на 40 000 за декабрь, срок 10 дней",
        "test",
        tenant,
        provider,
        "stub",
        FakeMCPClient(),
        db_conn,
    )
    assert result["ok"] is True
    assert result["order"]["client"] == "Ромашка"
    assert result["invoice"]["amount"] == "40000.00"
    assert result["invoice"]["url"]
    assert len(OrderRepository(db_conn).list_by_tenant("test")) == 1
    assert len(InvoiceRepository(db_conn).list_all()) == 1


@pytest.mark.asyncio
async def test_create_invoice_missing_amount(db_conn, tenant) -> None:
    provider = StubProvider(
        '{"client":"Ромашка","amount":null,"currency":"RUB",'
        '"period":"декабрь","terms_days":10,"items":[],"missing":[]}'
    )
    result = await create_invoice_from_text(
        "Выставь счёт Ромашке",
        "test",
        tenant,
        provider,
        "stub",
        FakeMCPClient(),
        db_conn,
    )
    assert result["ok"] is False
    assert "amount" in result["missing"]
    assert len(OrderRepository(db_conn).list_by_tenant("test")) == 0
