# FILE: scripts/seed.py
# PURPOSE: Загрузка сидов заказов и платежей в БД.
# INPUT: data/orders.seed.json, data/payments.seed.json
# OUTPUT: записи в SQLite
# DEPENDS: app.storage
# ACCEPTANCE: после запуска в БД три заказа и пять платежей
# TODO-VERIFY: нет

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.enums import OrderStatus, PaymentStatus
from app.domain.models import Order, Payment
from app.settings import get_settings
from app.storage.db import get_connection, init_db
from app.storage.repositories import OrderRepository, PaymentRepository


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    settings = get_settings()
    db_path = settings.db_path
    init_db(db_path)
    conn = get_connection(db_path)

    orders_raw = json.loads((root / "data" / "orders.seed.json").read_text(encoding="utf-8"))
    payments_raw = json.loads((root / "data" / "payments.seed.json").read_text(encoding="utf-8"))

    order_repo = OrderRepository(conn)
    for item in orders_raw:
        order_repo.add(Order(
            order_id=item["order_id"], tenant_id=item["tenant_id"], client=item["client"],
            amount=item["amount"], currency=item["currency"], period=item["period"],
            status=OrderStatus(item["status"]), invoice_id=item.get("invoice_id"),
        ))

    payment_repo = PaymentRepository(conn)
    for item in payments_raw:
        created = datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))
        payment_repo.upsert(Payment(
            payment_id=item["payment_id"], amount=item["amount"], currency=item["currency"],
            status=PaymentStatus(item["status"]), description=item.get("description", ""),
            created_at=created,
        ))

    conn.close()
    print(f"Сиды загружены: {len(orders_raw)} заказов, {len(payments_raw)} платежей")


if __name__ == "__main__":
    main()