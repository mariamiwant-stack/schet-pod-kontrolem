import pytest

from app.llm.provider import StubProvider
from app.llm.service import parse_order_text


@pytest.mark.asyncio
async def test_parse_order_text_normalizes() -> None:
    provider = StubProvider(
        '{"client":"Ромашка","amount":"40 000","currency":"rub",'
        '"period":"декабрь","terms_days":10,"items":[],"missing":[]}'
    )
    parsed, result = await parse_order_text("Выставь счёт", provider, "stub")
    assert parsed.client == "Ромашка"
    assert parsed.amount == "40000.00"
    assert parsed.currency == "RUB"
    assert parsed.terms_days == 10
    assert result.tokens_in == 0


@pytest.mark.asyncio
async def test_parse_order_missing_fields() -> None:
    provider = StubProvider(
        '{"client":null,"amount":null,"currency":"RUB",'
        '"period":null,"terms_days":null,"items":[],"missing":[]}'
    )
    parsed, _ = await parse_order_text("Выставь счёт", provider, "stub")
    assert "client" in parsed.missing
    assert "amount" in parsed.missing


@pytest.mark.asyncio
async def test_parse_order_clamps_terms() -> None:
    provider = StubProvider(
        '{"client":"К","amount":"1","currency":"RUB","terms_days":90,"missing":[]}'
    )
    parsed, _ = await parse_order_text("Выставь счёт", provider, "stub")
    assert parsed.terms_days == 30


@pytest.mark.asyncio
async def test_parse_order_accepts_code_fence() -> None:
    provider = StubProvider(
        '```json\n{"client":"К","amount":"1","currency":"RUB","missing":[]}\n```'
    )
    parsed, _ = await parse_order_text("Выставь счёт", provider, "stub")
    assert parsed.client == "К"
    assert parsed.amount == "1.00"
