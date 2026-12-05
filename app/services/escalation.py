# FILE: app/services/escalation.py
# PURPOSE: Правила эскалации просрочки.
# INPUT: заказ, конфиг, число дней просрочки
# OUTPUT: решение эскалировать или нет
# DEPENDS: app.domain.models
# ACCEPTANCE: порог по сумме и дням берётся из конфига
# TODO-VERIFY: нет

from typing import Any

from app.domain.models import Order


def _to_cents(amount: str) -> int:
    try:
        return round(float(amount) * 100)
    except (TypeError, ValueError):
        return 0


def should_escalate(order: Order, tenant: dict[str, Any], days_overdue: int) -> bool:
    threshold = tenant.get("escalation", {}).get("amount_threshold", 0)
    days = tenant.get("escalation", {}).get("days_overdue", 0)
    return days_overdue >= days and _to_cents(order.amount) >= _to_cents(str(threshold))


def escalation_message(order: Order, tenant: dict[str, Any]) -> str:
    money_threshold = tenant.get("escalation", {}).get("amount_threshold", 0)
    return (
        f"Эскалация: заказ {order.order_id} ({order.client}) не оплачен. "
        f"Сумма {order.amount} {order.currency} превышает порог {money_threshold}. "
        f"Требуется ручное решение."
    )