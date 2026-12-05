"""Русские подписи статусов для UI."""

ORDER_STATUS_LABELS: dict[str, str] = {
    "new": "Новый",
    "invoiced": "Счёт выставлен",
    "pending": "Ожидает оплаты",
    "partial": "Частично оплачен",
    "paid": "Оплачен",
    "overdue": "Просрочен",
    "disputed": "Спорный",
}

INVOICE_STATUS_LABELS: dict[str, str] = {
    "pending": "Ожидает оплаты",
    "succeeded": "Оплачен",
    "canceled": "Отменён",
}

PAYMENT_STATUS_LABELS: dict[str, str] = {
    "pending": "Ожидает",
    "waiting_for_capture": "Ожидает подтверждения",
    "succeeded": "Успешен",
    "canceled": "Отменён",
}

MATCH_DECISION_LABELS: dict[str, str] = {
    "auto": "Авто",
    "ask_human": "Вопрос человеку",
    "no_match": "Не найден",
}


def order_status_label(value: str) -> str:
    return ORDER_STATUS_LABELS.get(value, value)


def invoice_status_label(value: str) -> str:
    return INVOICE_STATUS_LABELS.get(value, value)


def payment_status_label(value: str) -> str:
    return PAYMENT_STATUS_LABELS.get(value, value)


def match_decision_label(value: str) -> str:
    return MATCH_DECISION_LABELS.get(value, value)
