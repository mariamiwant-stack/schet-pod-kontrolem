# FILE: scripts/backfill_recipients.py
# PURPOSE: Явная карта получателей для старых демо-счетов. Без угадывания по имени.
# INPUT: data/app.db
# OUTPUT: заполненные recipient_tenant_id у демо-заказов/счетов
# DEPENDS: app.storage
# ACCEPTANCE: повторный запуск идемпотентен; неизвестные ID не меняются.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.settings import get_settings
from app.storage.db import get_connection, init_db

RECIPIENTS = {
    "A-B032B3": "sfera",
    "A-33692B": "sfera",
    "A-5CE50F": "romashka",
    "A-0477C6": "romashka",
    "A-1044": "sfera",
}


def main() -> None:
    settings = get_settings()
    init_db(settings.db_path)
    conn = get_connection(settings.db_path)
    try:
        orders = 0
        invoices = 0
        for order_id, recipient in RECIPIENTS.items():
            cur = conn.execute(
                """UPDATE orders SET recipient_tenant_id = ?
                   WHERE order_id = ? AND tenant_id != ?""",
                (recipient, order_id, recipient),
            )
            orders += cur.rowcount
            cur = conn.execute(
                """UPDATE invoices SET recipient_tenant_id = ?
                   WHERE order_id = ? AND tenant_id != ?""",
                (recipient, order_id, recipient),
            )
            invoices += cur.rowcount
        conn.commit()
        print(f"Получатели обновлены: orders={orders}, invoices={invoices}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
