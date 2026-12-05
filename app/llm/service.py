# FILE: app/llm/service.py
# PURPOSE: LLM-разбор фразы мерчанта и генерация напоминания.
# INPUT: текст, провайдер, модель
# OUTPUT: структурированный заказ или текст напоминания
# DEPENDS: pydantic, app.llm.provider, app.services.reminders
# ACCEPTANCE: JSON валидируется, сумма нормализуется, при ошибке — LLMError/fallback
# TODO-VERIFY: нет — контракт проверен на DeepSeek

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from app.domain.errors import LLMError
from app.domain.models import Order
from app.llm.provider import LLMResult, Provider
from app.services.reminders import build_reminder

SYSTEM_PARSE = """Ты — ассистент B2B-дебиторки. Из фразы мерчанта извлеки данные счёта.
Верни ТОЛЬКО JSON без пояснений и markdown:
{"client": "имя или null", "amount": "сумма строкой с двумя знаками или null", "currency": "RUB", "period": "период или null", "terms_days": 10 или null, "items": [{"description": "позиция", "quantity": 1, "price": "100.00"}], "missing": ["чего не хватает"]}
Правила: не выдумывай сумму, срок и имя. Если данных нет — null и добавь поле в missing.
items необязательны; не добавляй items в missing.
Сумму "40 000" верни как "40000.00". Срок — целое число дней, не больше 30."""

SYSTEM_REMINDER = """Ты — вежливый ассистент B2B-дебиторки. Напиши короткое напоминание об оплате.
Сохрани сумму, номер заказа, номер счёта, срок и ссылку. Тон: {tone}. Без угроз и юридических формулировок."""


class ParsedOrder(BaseModel):
    client: str | None = None
    amount: str | float | int | None = None
    currency: str = "RUB"
    period: str | None = None
    terms_days: int | str | None = None
    items: list[dict[str, Any]] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise LLMError(f"LLM не вернул JSON: {text[:200]}")
    try:
        data = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError(f"LLM вернул битый JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise LLMError("LLM вернул не объект")
    return data


def _normalize_amount(value: Any) -> str | None:
    if value is None:
        return None
    raw = str(value).replace(" ", "").replace("\u00a0", "").replace(",", ".")
    try:
        return f"{float(raw):.2f}"
    except ValueError:
        return None


def _normalize_terms(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return max(1, min(int(value), 30))
    except (TypeError, ValueError):
        return None


async def parse_order_text(
    text: str, provider: Provider, model: str
) -> tuple[ParsedOrder, LLMResult]:
    messages = [
        {"role": "system", "content": SYSTEM_PARSE},
        {"role": "user", "content": text},
    ]
    result = await provider.complete(messages, model)
    parsed = ParsedOrder.model_validate(_extract_json(result.text))
    parsed.amount = _normalize_amount(parsed.amount)
    parsed.terms_days = _normalize_terms(parsed.terms_days)
    parsed.currency = (parsed.currency or "RUB").upper()
    if not parsed.client and "client" not in parsed.missing:
        parsed.missing.append("client")
    if parsed.amount is None and "amount" not in parsed.missing:
        parsed.missing.append("amount")
    return parsed, result


async def build_reminder_text(
    order: Order, tenant: dict[str, Any], day: int, provider: Provider, model: str
) -> str:
    fallback = build_reminder(order, tenant, day)
    tone = tenant.get("tone", "formal")
    payload = (
        f"Заказ: {order.order_id}\nКлиент: {order.client}\nСумма: {order.amount} {order.currency}\n"
        f"Счёт: {order.invoice_id or '—'}\nДней до/после срока: {day}\n"
        f"Ссылка: {getattr(order, 'link', None) or '—'}"
    )
    try:
        result = await provider.complete(
            [
                {"role": "system", "content": SYSTEM_REMINDER.format(tone=tone)},
                {"role": "user", "content": payload},
            ],
            model,
        )
        return result.text.strip() or fallback
    except Exception:  # noqa: BLE001
        return fallback
