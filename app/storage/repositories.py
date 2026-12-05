# FILE: app/storage/repositories.py
# PURPOSE: Репозитории заказов, счетов, платежей, сопоставлений и журнала.
# INPUT: соединение с БД
# OUTPUT: записи и списки
# DEPENDS: app.storage.db, app.domain.models
# ACCEPTANCE: CRUD без бизнес-логики, только SQL; ключи идемпотентности не дублируются
# TODO-VERIFY: нет

import sqlite3
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.domain.enums import InvoiceStatus, OrderStatus, PaymentStatus
from app.domain.errors import NotFoundError
from app.domain.models import Invoice, Order, Payment


class OrderRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def add(self, order: Order) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO orders
               (order_id, tenant_id, client, amount, currency, period, status,
                invoice_id, recipient_tenant_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (order.order_id, order.tenant_id, order.client, order.amount,
             order.currency, order.period, order.status.value, order.invoice_id,
             order.recipient_tenant_id),
        )
        self.conn.commit()

    def get(self, order_id: str) -> Order:
        row = self.conn.execute(
            "SELECT * FROM orders WHERE order_id = ?", (order_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"заказ {order_id} не найден")
        return self._row_to_order(row)

    def list_open(self, tenant_id: str) -> list[Order]:
        rows = self.conn.execute(
            """SELECT * FROM orders
               WHERE tenant_id = ? AND status NOT IN ('paid', 'disputed', 'overdue')""",
            (tenant_id,),
        ).fetchall()
        return [self._row_to_order(r) for r in rows]

    def list_by_tenant(self, tenant_id: str) -> list[Order]:
        rows = self.conn.execute(
            "SELECT * FROM orders WHERE tenant_id = ?", (tenant_id,)
        ).fetchall()
        return [self._row_to_order(r) for r in rows]

    def mark_paid(self, order_id: str, payment_id: str | None = None) -> None:
        self.conn.execute(
            "UPDATE orders SET status = 'paid', invoice_id = COALESCE(?, invoice_id) WHERE order_id = ?",
            (payment_id, order_id),
        )
        self.conn.commit()

    def update_status(self, order_id: str, status: str | OrderStatus) -> None:
        value = status.value if isinstance(status, OrderStatus) else status
        self.conn.execute(
            "UPDATE orders SET status = ? WHERE order_id = ?", (value, order_id)
        )
        self.conn.commit()

    def _row_to_order(self, row: sqlite3.Row) -> Order:
        return Order(
            order_id=row["order_id"], tenant_id=row["tenant_id"], client=row["client"],
            amount=row["amount"], currency=row["currency"], period=row["period"],
            status=OrderStatus(row["status"]), invoice_id=row["invoice_id"],
            recipient_tenant_id=row["recipient_tenant_id"],
        )


class InvoiceRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def upsert(self, invoice: Invoice) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO invoices
               (invoice_id, tenant_id, order_id, amount, currency, status,
                description, expires_at, url, payment_id, recipient_tenant_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (invoice.invoice_id, invoice.tenant_id, invoice.order_id, invoice.amount,
             invoice.currency, invoice.status.value, invoice.description,
             invoice.expires_at.isoformat() if invoice.expires_at else None,
             invoice.url, invoice.payment_id, invoice.recipient_tenant_id),
        )
        self.conn.commit()

    def get(self, invoice_id: str) -> Invoice:
        row = self.conn.execute(
            "SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"счёт {invoice_id} не найден")
        return self._row_to_invoice(row)

    def list_open(self, tenant_id: str) -> list[Invoice]:
        rows = self.conn.execute(
            """SELECT * FROM invoices
               WHERE tenant_id = ? AND status IN ('pending', 'succeeded')""",
            (tenant_id,),
        ).fetchall()
        return [self._row_to_invoice(r) for r in rows]

    def list_all(self) -> list[Invoice]:
        rows = self.conn.execute("SELECT * FROM invoices").fetchall()
        return [self._row_to_invoice(r) for r in rows]

    def _row_to_invoice(self, row: sqlite3.Row) -> Invoice:
        return Invoice(
            invoice_id=row["invoice_id"], tenant_id=row["tenant_id"],
            order_id=row["order_id"], amount=row["amount"], currency=row["currency"],
            status=InvoiceStatus(row["status"]), description=row["description"] or "",
            expires_at=datetime.fromisoformat(row["expires_at"]) if row["expires_at"] else datetime.now(UTC),
            url=row["url"], payment_id=row["payment_id"],
            recipient_tenant_id=row["recipient_tenant_id"],
        )


class PaymentRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def upsert(self, payment: Payment) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO payments
               (payment_id, tenant_id, amount, currency, description, status, method, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (payment.payment_id, payment.tenant_id, payment.amount, payment.currency,
             payment.description,
             payment.status.value if isinstance(payment.status, PaymentStatus) else payment.status,
             payment.payment_method,
             payment.created_at.isoformat() if payment.created_at else None),
        )
        self.conn.commit()

    def list_all(self, tenant_id: str | None = None) -> list[Payment]:
        if tenant_id is None:
            rows = self.conn.execute("SELECT * FROM payments").fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM payments WHERE tenant_id = ?", (tenant_id,)
            ).fetchall()
        return [self._row_to_payment(r) for r in rows]

    def list_by_tenant(self, tenant_id: str) -> list[Payment]:
        return self.list_all(tenant_id)

    def _row_to_payment(self, row: sqlite3.Row) -> Payment:
        return Payment(
            payment_id=row["payment_id"], amount=row["amount"], currency=row["currency"],
            status=PaymentStatus(row["status"]), description=row["description"] or "",
            created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else datetime.now(UTC),
            payment_method=row["method"], tenant_id=row["tenant_id"],
        )


class MatchRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def exists(self, payment_id: str, invoice_id: str, tenant_id: str = "") -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM matches WHERE payment_id = ? AND invoice_id = ? AND tenant_id = ?",
            (payment_id, invoice_id, tenant_id),
        ).fetchone()
        return row is not None

    def exists_for_payment(self, payment_id: str, tenant_id: str = "") -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM matches WHERE payment_id = ? AND tenant_id = ?",
            (payment_id, tenant_id),
        ).fetchone()
        return row is not None

    def create(
        self, payment_id: str, invoice_id: str, confidence: float, decision: str,
        tenant_id: str = "",
    ) -> None:
        self.conn.execute(
            """INSERT OR IGNORE INTO matches
               (tenant_id, payment_id, invoice_id, confidence, decision)
               VALUES (?, ?, ?, ?, ?)""",
            (tenant_id, payment_id, invoice_id, confidence, decision),
        )
        self.conn.commit()

    def list_all(self, tenant_id: str | None = None) -> list[dict[str, Any]]:
        if tenant_id is None:
            rows = self.conn.execute("SELECT * FROM matches ORDER BY id").fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM matches WHERE tenant_id = ? ORDER BY id", (tenant_id,)
            ).fetchall()
        return [dict(r) for r in rows]


class TenantKeyRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create(self, tenant_id: str, key_hash: str, key_prefix: str) -> str:
        key_id = uuid4().hex
        self.conn.execute(
            """INSERT INTO tenant_api_keys (id, tenant_id, key_hash, key_prefix)
               VALUES (?, ?, ?, ?)""",
            (key_id, tenant_id, key_hash, key_prefix),
        )
        self.conn.commit()
        return key_id

    def find_active_by_hash(self, key_hash: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            """SELECT * FROM tenant_api_keys
               WHERE key_hash = ? AND revoked_at IS NULL""",
            (key_hash,),
        ).fetchone()
        return dict(row) if row else None

    def list_for_tenant(self, tenant_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """SELECT id, tenant_id, key_prefix, created_at, revoked_at, last_used_at
               FROM tenant_api_keys WHERE tenant_id = ? ORDER BY created_at DESC""",
            (tenant_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def revoke(self, tenant_id: str, key_id: str) -> bool:
        cur = self.conn.execute(
            """UPDATE tenant_api_keys SET revoked_at = CURRENT_TIMESTAMP
               WHERE id = ? AND tenant_id = ? AND revoked_at IS NULL""",
            (key_id, tenant_id),
        )
        self.conn.commit()
        return cur.rowcount > 0

    def touch(self, key_id: str) -> None:
        self.conn.execute(
            "UPDATE tenant_api_keys SET last_used_at = CURRENT_TIMESTAMP WHERE id = ?",
            (key_id,),
        )
        self.conn.commit()


class LLMSettingsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get(self, tenant_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM tenant_llm_settings WHERE tenant_id = ?", (tenant_id,)
        ).fetchone()
        return dict(row) if row else None

    def upsert(
        self, tenant_id: str, provider: str, base_url: str | None, model: str | None,
        encrypted_api_key: str, key_last4: str, extra_json: str | None = None,
        status: str = "unchecked",
    ) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO tenant_llm_settings
               (tenant_id, provider, base_url, model, encrypted_api_key, key_last4,
                extra_json, status, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (tenant_id, provider, base_url, model, encrypted_api_key, key_last4,
             extra_json, status),
        )
        self.conn.commit()

    def delete(self, tenant_id: str) -> None:
        self.conn.execute(
            "DELETE FROM tenant_llm_settings WHERE tenant_id = ?", (tenant_id,)
        )
        self.conn.commit()


class IdempotencyRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get(self, tenant_id: str, key: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM idempotency_keys WHERE tenant_id = ? AND key = ?",
            (tenant_id, key),
        ).fetchone()
        return dict(row) if row else None

    def create(self, tenant_id: str, key: str, order_id: str, invoice_id: str) -> None:
        self.conn.execute(
            """INSERT OR IGNORE INTO idempotency_keys
               (tenant_id, key, order_id, invoice_id) VALUES (?, ?, ?, ?)""",
            (tenant_id, key, order_id, invoice_id),
        )
        self.conn.commit()


class ReminderLogRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def was_sent(self, tenant_id: str, order_id: str, day: int) -> bool:
        row = self.conn.execute(
            """SELECT 1 FROM reminder_log
               WHERE tenant_id = ? AND order_id = ? AND day = ?""",
            (tenant_id, order_id, day),
        ).fetchone()
        return row is not None

    def mark_sent(self, tenant_id: str, order_id: str, day: int) -> None:
        self.conn.execute(
            """INSERT OR IGNORE INTO reminder_log (tenant_id, order_id, day)
               VALUES (?, ?, ?)""",
            (tenant_id, order_id, day),
        )
        self.conn.commit()


class WebhookEventRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def seen(self, event_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM webhook_events WHERE event_id = ?", (event_id,)
        ).fetchone()
        return row is not None

    def mark(self, event_id: str, status: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO webhook_events (event_id, status) VALUES (?, ?)",
            (event_id, status),
        )
        self.conn.commit()


class AuditRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def log(self, tenant_id: str, action: str, payload: str | None = None) -> None:
        self.conn.execute(
            "INSERT INTO audit_log (tenant_id, action, payload) VALUES (?, ?, ?)",
            (tenant_id, action, payload),
        )
        self.conn.commit()