# FILE: app/domain/models.py
# PURPOSE: Доменные модели заказа, счёта, платежа и гипотезы сопоставления.
# INPUT: данные из реестра, MCP и LLM
# OUTPUT: dataclass-объекты
# DEPENDS: app.domain.enums
# ACCEPTANCE: объекты создаются без побочных эффектов; суммы хранятся как строки с 2 знаками
# TODO-VERIFY: нет

from dataclasses import dataclass
from datetime import datetime

from app.domain.enums import InvoiceStatus, OrderStatus, PaymentStatus


@dataclass
class Order:
    order_id: str
    tenant_id: str
    client: str
    amount: str
    currency: str
    period: str
    status: OrderStatus
    invoice_id: str | None = None
    recipient_tenant_id: str | None = None


@dataclass
class Invoice:
    invoice_id: str
    tenant_id: str
    amount: str
    currency: str
    status: InvoiceStatus
    description: str
    expires_at: datetime
    order_id: str | None = None
    url: str | None = None
    payment_id: str | None = None
    recipient_tenant_id: str | None = None


@dataclass
class Payment:
    payment_id: str
    amount: str
    currency: str
    status: PaymentStatus
    description: str
    created_at: datetime
    payment_method: str | None = None
    tenant_id: str = ""


@dataclass
class MatchHypothesis:
    invoice_id: str
    confidence: float
    reason: str
    split: bool = False