# FILE: scripts/smoke_mcp.py
# PURPOSE: Проверка доступа к MCP: tools/list и create_payment; счёт — только на боевом магазине.
# INPUT: MCP_BASE_URL, MCP_TOKEN из env; SMOKE_INVOICE=1 для создания счёта
# OUTPUT: отчёт в консоль
# DEPENDS: httpx, app.settings, app.mcp.client
# ACCEPTANCE: печатает список инструментов и id созданного платежа; счёт — только с SMOKE_INVOICE=1
# TODO-VERIFY: нет — без токена падает с понятной ошибкой, не создавая операций

import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta

from app.mcp.client import MCPClient
from app.settings import get_settings


async def main() -> None:
    settings = get_settings()
    if not settings.mcp_token:
        print("MCP_TOKEN не задан. Заполните .env (Интеграция → Доступы к магазину → Токены для MCP-сервера).")
        print("Создание счетов в тестовом магазине недоступно — нужен боевой магазин.")
        sys.exit(1)

    client = MCPClient(settings.mcp_base_url, settings.mcp_token)
    try:
        tools = await client.list_tools()
        print(f"Доступно инструментов: {len(tools)}")
        for tool in tools:
            print(f"  - {tool.get('name')}: {tool.get('description', '')[:80]}")

        payment = await client.create_payment(
            {
                "amount": {"value": "100.00", "currency": "RUB"},
                "description": "Smoke test payment",
            }
        )
        print(f"Платёж создан: id={payment['id']} status={payment['status']} url={payment.get('confirmation_url')}")

        if os.getenv("SMOKE_INVOICE") != "1":
            print("Счёт не создавался: в тестовом магазине счета недоступны. Для боевого магазина: SMOKE_INVOICE=1")
            return

        now = datetime.now(UTC)
        expires = (now + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        invoice = await client.create_invoice(
            {
                "amount": {"value": "100.00", "currency": "RUB"},
                "expires_at": expires,
                "cart": [
                    {"description": "Тестовый счёт", "price": {"value": "100.00", "currency": "RUB"}, "quantity": 1}
                ],
                "description": "Smoke test invoice",
            }
        )
        print(f"Счёт создан: id={invoice['id']} status={invoice['status']} url={invoice.get('url')}")
    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
