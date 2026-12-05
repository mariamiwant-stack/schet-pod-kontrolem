import pytest

from app.domain.errors import ConfigError
from app.llm.provider import (
    GigaChatProvider,
    HTTPProvider,
    StubProvider,
    YandexGPTProvider,
    build_provider,
)
from app.llm.tenant import provider_for_tenant
from app.mcp.client import FakeMCPClient
from app.services.demo import create_invoice_from_text
from app.settings import Settings
from app.storage.repositories import OrderRepository


def test_stub_provider() -> None:
    assert isinstance(build_provider("stub", ""), StubProvider)


def test_openai_compatible_provider() -> None:
    provider = build_provider("deepseek", "key", "https://api.deepseek.com")
    assert isinstance(provider, HTTPProvider)


def test_gigachat_requires_pair() -> None:
    with pytest.raises(ConfigError):
        GigaChatProvider("only-key")


def test_yandex_requires_folder() -> None:
    with pytest.raises(ConfigError):
        YandexGPTProvider("key", "")


def test_tenant_provider_falls_back_to_stub(db_conn) -> None:
    settings = Settings(app_env="development", llm_provider="stub")
    provider, model = provider_for_tenant(settings, db_conn, "tenant-a")
    assert isinstance(provider, StubProvider)
    assert model == "stub"


@pytest.mark.asyncio
async def test_invoice_creation_is_idempotent(db_conn, tenant) -> None:
    provider = StubProvider(
        '{"client":"Копыта","amount":"100","currency":"RUB",'
        '"period":"январь","terms_days":10,"items":[],"missing":[]}'
    )
    kwargs = {
        "text": "Выставь счёт Копытам на 100 за январь, срок 10 дней",
        "tenant_id": "test",
        "tenant": tenant,
        "provider": provider,
        "model": "stub",
        "mcp": FakeMCPClient(),
        "conn": db_conn,
        "idempotency_key": "idem-1",
    }
    first = await create_invoice_from_text(**kwargs)
    second = await create_invoice_from_text(**kwargs)
    assert first["ok"] is True
    assert second["idempotent"] is True
    assert len(OrderRepository(db_conn).list_by_tenant("test")) == 1
