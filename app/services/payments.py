# FILE: app/services/payments.py
# PURPOSE: Чтение платежей и возвратов.
# INPUT: период, фильтры
# OUTPUT: список платежей
# DEPENDS: app.mcp.client
# ACCEPTANCE: возвращает платежи за период с пагинацией
# TODO-VERIFY: нет

from datetime import datetime

from app.domain.enums import PaymentStatus
from app.domain.models import Payment


def _to_utc_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=__import__("datetime").timezone.utc)
    return dt.astimezone(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_payment(row: dict, tenant_id: str = "") -> Payment:
    amount = row.get("amount") or {}
    created = row.get("created_at")
    if created:
        created_dt = datetime.fromisoformat(created)
    else:
        created_dt = datetime.now(__import__("datetime").timezone.utc)
    return Payment(
        payment_id=row["id"],
        amount=str(amount.get("value", "")),
        currency=amount.get("currency", "RUB"),
        status=PaymentStatus(row.get("status", "pending")),
        description=row.get("description") or "",
        created_at=created_dt,
        payment_method=row.get("payment_method"),
        tenant_id=tenant_id,
    )


async def list_payments(
    date_from: datetime, date_to: datetime, mcp, tenant_id: str = ""
) -> list[Payment]:
    items: list[dict] = []
    filters: dict = {
        "created_at_gte": _to_utc_iso(date_from),
        "created_at_lte": _to_utc_iso(date_to),
        "limit": 100,
    }
    while True:
        data = await mcp.get_payments_list(filters)
        items.extend(data.get("items", []))
        next_cursor = data.get("next_cursor")
        if not next_cursor:
            break
        filters["next_cursor"] = next_cursor
    return [_parse_payment(item, tenant_id) for item in items]


async def get_payment(payment_id: str, mcp, tenant_id: str = "") -> Payment:
    data = await mcp.get_payment(payment_id)
    return _parse_payment(data, tenant_id)


async def list_refunds(payment_id: str, mcp) -> list[dict]:
    return await mcp.get_refunds_list({"payment_id": payment_id})