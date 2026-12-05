# FILE: app/services/reminders.py
# PURPOSE: Тексты напоминаний и расписание.
# INPUT: заказ, конфиг тенанта, день отсрочки
# OUTPUT: сообщение для канала
# DEPENDS: app.llm.provider
# ACCEPTANCE: напоминание содержит сумму, номер счёта, срок и ссылку
# TODO-VERIFY: нет

from typing import Any

from app.domain.models import Order


def _format_money(amount: str, currency: str = "RUB") -> str:
    try:
        return f"{float(amount):,.2f} {currency}".replace(",", " ")
    except ValueError:
        return f"{amount} {currency}"


def _tonal(greeting: str, order: Order) -> str:
    return f"{greeting} {order.client}"


def build_reminder(order: Order, tenant: dict[str, Any], day: int) -> str:
    tone = tenant.get("tone", "formal")
    money = _format_money(order.amount, order.currency)
    if day > 0:
        head = "Напоминаем об оплате" if tone == "formal" else "Привет! Напомним про оплату"
        lines = [
            f"{head} по заказу {order.order_id}",
            f"Сумма: {money}",
            f"Счёт: {order.invoice_id or '—'}",
            f"Осталось дней: {day}",
        ]
    elif day == 0:
        lines = [
            f"Срок оплаты по заказу {order.order_id} истекает сегодня",
            f"Сумма: {money}",
        ]
    else:
        lines = [
            f"Заказ {order.order_id} просрочен на {-day} дн.",
            f"Сумма: {money}",
            f"Счёт: {order.invoice_id or '—'}",
        ]
    link = getattr(order, "link", None)
    return "\n".join(lines) + ("\nСсылка на оплату: " + (link or "—") if link else "")


def next_reminder_day(tenant: dict[str, Any], days_left: int) -> int | None:
    schedule = sorted(tenant.get("reminder_schedule", []), reverse=True)
    for day in schedule:
        if day <= days_left:
            return day
    return None