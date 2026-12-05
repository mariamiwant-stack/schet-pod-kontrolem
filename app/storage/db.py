# FILE: app/storage/db.py
# PURPOSE: Подключение к SQLite и инициализация схемы.
# INPUT: путь к файлу БД
# OUTPUT: соединение
# DEPENDS: sqlite3
# ACCEPTANCE: init_db создаёт таблицы из миграции идемпотентно
# TODO-VERIFY: нет

import sqlite3
from pathlib import Path


def get_connection(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db(db_path: str) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(_read_migration("001_init.sql"))
        _ensure_columns(conn)
        conn.executescript(_read_migration("002_production.sql"))
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES ('001'), ('002')"
        )
        conn.commit()
    finally:
        conn.close()


def _ensure_columns(conn: sqlite3.Connection) -> None:
    invoice_columns = {row[1] for row in conn.execute("PRAGMA table_info(invoices)").fetchall()}
    if "url" not in invoice_columns:
        conn.execute("ALTER TABLE invoices ADD COLUMN url TEXT")
    if "recipient_tenant_id" not in invoice_columns:
        conn.execute("ALTER TABLE invoices ADD COLUMN recipient_tenant_id TEXT")

    order_columns = {row[1] for row in conn.execute("PRAGMA table_info(orders)").fetchall()}
    if "recipient_tenant_id" not in order_columns:
        conn.execute("ALTER TABLE orders ADD COLUMN recipient_tenant_id TEXT")

    payment_columns = {row[1] for row in conn.execute("PRAGMA table_info(payments)").fetchall()}
    if "tenant_id" not in payment_columns:
        conn.execute("ALTER TABLE payments ADD COLUMN tenant_id TEXT NOT NULL DEFAULT ''")

    match_columns = {row[1] for row in conn.execute("PRAGMA table_info(matches)").fetchall()}
    if "tenant_id" not in match_columns:
        conn.execute("ALTER TABLE matches ADD COLUMN tenant_id TEXT NOT NULL DEFAULT ''")


def _read_migration(name: str) -> str:
    return (Path(__file__).parent / "migrations" / name).read_text(encoding="utf-8")