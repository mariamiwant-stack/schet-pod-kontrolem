# FILE: app/mcp/schemas.py
# PURPOSE: Схемы запросов и ответов MCP.
# INPUT: сырой JSON
# OUTPUT: pydantic-модели
# DEPENDS: pydantic
# ACCEPTANCE: валидируют ответы create_invoice, get_invoice, get_payment, get_payments_list
# TODO-VERIFY: нет — поля сверены со справочником инструментов MCP ЮKassa

from pydantic import BaseModel, Field


class Amount(BaseModel):
    value: str
    currency: str


class CartItem(BaseModel):
    description: str = Field(max_length=128)
    price: Amount
    quantity: float


class InvoiceCreateRequest(BaseModel):
    amount: Amount
    expires_at: str
    cart: list[CartItem]
    description: str | None = Field(default=None, max_length=128)
    gateway_id: str | None = None


class PaymentCreateRequest(BaseModel):
    amount: Amount
    description: str | None = Field(default=None, max_length=128)
    gateway_id: str | None = None


class PaymentDetails(BaseModel):
    id: str | None = None
    status: str | None = None


class InvoiceResponse(BaseModel):
    id: str
    status: str
    amount: Amount
    url: str | None = None
    description: str | None = None
    expires_at: str | None = None
    payment_details: PaymentDetails | None = None


class PaymentResponse(BaseModel):
    id: str
    status: str
    amount: Amount
    confirmation_url: str | None = None
    description: str | None = None
    payment_method: str | None = None
    created_at: str | None = None


class PaymentsListResponse(BaseModel):
    items: list[PaymentResponse] = []
    next_cursor: str | None = None