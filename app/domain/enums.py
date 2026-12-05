# FILE: app/domain/enums.py
# PURPOSE: Перечисления статусов и решений.
# INPUT: нет
# OUTPUT: enum-классы
# DEPENDS: нет
# ACCEPTANCE: значения совпадают со статусами MCP ЮKassa (сверено с документацией)
# TODO-VERIFY: нет

from enum import StrEnum


class OrderStatus(StrEnum):
    NEW = "new"
    INVOICED = "invoiced"
    PENDING = "pending"
    PARTIAL = "partial"
    PAID = "paid"
    OVERDUE = "overdue"
    DISPUTED = "disputed"


class InvoiceStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    CANCELED = "canceled"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    WAITING_FOR_CAPTURE = "waiting_for_capture"
    SUCCEEDED = "succeeded"
    CANCELED = "canceled"


class MatchDecision(StrEnum):
    AUTO = "auto"
    ASK_HUMAN = "ask_human"
    NO_MATCH = "no_match"