# FILE: app/mcp/client.py
# PURPOSE: Клиент MCP-сервера ЮKassa: вызовы инструментов и разбор ответов.
# INPUT: URL, токен, параметры инструмента
# OUTPUT: словарь результата MCP
# DEPENDS: httpx, app.settings
# ACCEPTANCE: smoke на tools/list и create_invoice проходит
# TODO-VERIFY: нет — транспорт Streamable HTTP, JSON-RPC 2.0, авторизация Bearer по документации

import json
import uuid
from typing import Any

import httpx

from app.domain.errors import MCPError

MCP_TOOLS: dict[str, str] = {
    "create_payment": "создать одностадийный платёж (Умный платёж), вернуть ссылку на оплату",
    "get_payment": "получить информацию о платеже по id",
    "get_payments": "получить список платежей с фильтрами и пагинацией",
    "create_invoice": "создать счёт, вернуть ссылку на страницу счёта",
    "get_invoice": "получить информацию о счёте по id, включая payment_details",
    "get_refund": "получить информацию о возврате по id",
    "get_refunds": "получить список возвратов с фильтрами",
}

TOOL_ALIASES: dict[str, str] = {
    "get_payments_list": "get_payments",
    "get_refunds_list": "get_refunds",
}


class MCPClient:
    def __init__(self, base_url: str, token: str, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._client = httpx.AsyncClient(timeout=timeout)
        self._id_counter = 0

    def _next_id(self) -> int:
        self._id_counter += 1
        return self._id_counter

    async def _call(self, method: str, params: dict[str, Any]) -> Any:
        if not self.token:
            raise MCPError("MCP_TOKEN не задан: заполните .env")
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": method,
            "params": params,
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        try:
            response = await self._client.post(
                self.base_url,
                headers=headers,
                content=json.dumps(payload, ensure_ascii=False),
            )
        except httpx.HTTPError as exc:
            raise MCPError(f"сетевая ошибка MCP: {exc}") from exc
        if response.status_code >= 400:
            raise MCPError(f"MCP вернул HTTP {response.status_code}: {response.text[:300]}")
        try:
            data = response.json()
        except ValueError:
            raise MCPError("MCP вернул не-JSON ответ") from None
        if isinstance(data, list) and data:
            data = data[0]
        if not isinstance(data, dict):
            raise MCPError("некорректный ответ MCP")
        if isinstance(data.get("result"), dict) and "content" in data["result"]:
            text_parts = []
            for part in data["result"]["content"]:
                if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                    text_parts.append(part["text"])
            result_text = "\n".join(text_parts)
            try:
                return json.loads(result_text)
            except (ValueError, TypeError):
                raise MCPError(f"MCP вернул неструктурированный текст: {result_text[:200]}") from None
        if "error" in data:
            error = data["error"]
            raise MCPError(f"MCP error: {error}")
        if "result" in data:
            return data["result"]
        raise MCPError("ответ MCP без result и без error")

    async def list_tools(self) -> list[dict[str, Any]]:
        result = await self._call("tools/list", {})
        return list(result.get("tools", []))

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        actual = TOOL_ALIASES.get(name, name)
        if actual not in MCP_TOOLS:
            raise MCPError(f"инструмент {name!r} недоступен через MCP ЮKassa")
        return await self._call("tools/call", {"name": actual, "arguments": arguments})

    async def create_payment(self, payload: dict[str, Any]) -> dict[str, Any]:
        result = await self.call_tool("create_payment", payload)
        if not isinstance(result, dict):
            raise MCPError("create_payment вернул не-объект")
        return result

    async def create_invoice(self, payload: dict[str, Any]) -> dict[str, Any]:
        result = await self.call_tool("create_invoice", payload)
        if not isinstance(result, dict):
            raise MCPError("create_invoice вернул не-объект")
        return result

    async def get_invoice(self, invoice_id: str) -> dict[str, Any]:
        result = await self.call_tool("get_invoice", {"id": invoice_id})
        if not isinstance(result, dict):
            raise MCPError("get_invoice вернул не-объект")
        return result

    async def get_payment(self, payment_id: str) -> dict[str, Any]:
        result = await self.call_tool("get_payment", {"id": payment_id})
        if not isinstance(result, dict):
            raise MCPError("get_payment вернул не-объект")
        return result

    async def get_payments_list(self, filters: dict[str, Any]) -> dict[str, Any]:
        result = await self.call_tool("get_payments", filters or {})
        if not isinstance(result, dict):
            raise MCPError("get_payments вернул не-объект")
        return result

    async def get_refund(self, refund_id: str) -> dict[str, Any]:
        result = await self.call_tool("get_refund", {"id": refund_id})
        if not isinstance(result, dict):
            raise MCPError("get_refund вернул не-объект")
        return result

    async def get_refunds_list(self, filters: dict[str, Any]) -> dict[str, Any]:
        result = await self.call_tool("get_refunds", filters or {})
        if not isinstance(result, dict):
            raise MCPError("get_refunds вернул не-объект")
        return result

    async def aclose(self) -> None:
        await self._client.aclose()


class FakeMCPClient:
    """Офлайн-заглушка для демо и тестов: локальные словари, ничего не уходит наружу."""

    def __init__(self, invoices: dict[str, dict[str, Any]] | None = None,
                 payments: list[dict[str, Any]] | None = None) -> None:
        self.invoices: dict[str, dict[str, Any]] = dict(invoices or {})
        self.payments: list[dict[str, Any]] = list(payments or [])

    async def list_tools(self) -> list[dict[str, Any]]:
        return [{"name": name, "description": desc} for name, desc in MCP_TOOLS.items()]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        name = TOOL_ALIASES.get(name, name)
        if name == "create_payment":
            return self._fake_create_payment(arguments)
        if name == "create_invoice":
            return self._fake_create_invoice(arguments)
        if name == "get_invoice":
            return self._fake_get_invoice(arguments["id"])
        if name == "get_payments":
            return {"items": self.payments}
        if name == "get_payment":
            for p in self.payments:
                if p["id"] == arguments["id"]:
                    return p
            raise MCPError("платёж не найден")
        if name in ("get_refund", "get_refunds"):
            return {"items": []} if name == "get_refunds" else {"id": arguments.get("id")}
        raise MCPError(f"инструмент {name!r} недоступен")

    def _fake_create_payment(self, arguments: dict[str, Any]) -> dict[str, Any]:
        payment_id = f"pay-{uuid.uuid4().hex[:8]}"
        return {
            "id": payment_id,
            "status": "pending",
            "amount": arguments["amount"],
            "confirmation_url": f"https://yookassa.ru/checkout/{payment_id}",
            "description": arguments.get("description"),
        }

    def _fake_create_invoice(self, arguments: dict[str, Any]) -> dict[str, Any]:
        invoice_id = f"inv-{uuid.uuid4().hex[:8]}"
        invoice = {
            "id": invoice_id,
            "status": "pending",
            "amount": arguments["amount"],
            "url": f"https://pay.yookassa.ru/{invoice_id}",
            "description": arguments.get("description"),
            "expires_at": arguments.get("expires_at"),
        }
        self.invoices[invoice_id] = invoice
        return invoice

    def _fake_get_invoice(self, invoice_id: str) -> dict[str, Any]:
        try:
            return self.invoices[invoice_id]
        except KeyError:
            raise MCPError(f"счёт {invoice_id} не найден") from None

    async def create_payment(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.call_tool("create_payment", payload)

    async def create_invoice(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.call_tool("create_invoice", payload)

    async def get_invoice(self, invoice_id: str) -> dict[str, Any]:
        return await self.call_tool("get_invoice", {"id": invoice_id})

    async def get_payment(self, payment_id: str) -> dict[str, Any]:
        return await self.call_tool("get_payment", {"id": payment_id})

    async def get_payments_list(self, filters: dict[str, Any]) -> dict[str, Any]:
        return await self.call_tool("get_payments", filters or {})

    async def get_refunds_list(self, filters: dict[str, Any]) -> dict[str, Any]:
        return await self.call_tool("get_refunds", filters or {})

    async def aclose(self) -> None:
        return None