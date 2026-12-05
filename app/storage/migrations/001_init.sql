-- Схема реестра: заказы, счета, платежи, сопоставления, журнал.

CREATE TABLE IF NOT EXISTS orders (
    order_id    TEXT PRIMARY KEY,
    tenant_id   TEXT NOT NULL,
    client      TEXT NOT NULL,
    amount      TEXT NOT NULL,
    currency    TEXT NOT NULL,
    period      TEXT NOT NULL,
    status      TEXT NOT NULL,
    invoice_id  TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id  TEXT PRIMARY KEY,
    tenant_id   TEXT NOT NULL,
    order_id    TEXT,
    amount      TEXT NOT NULL,
    currency    TEXT NOT NULL,
    status      TEXT NOT NULL,
    description TEXT,
    expires_at  TEXT,
    url         TEXT,
    payment_id  TEXT
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id  TEXT PRIMARY KEY,
    amount      TEXT NOT NULL,
    currency    TEXT NOT NULL,
    description TEXT,
    status      TEXT NOT NULL,
    method      TEXT,
    created_at  TEXT
);

CREATE TABLE IF NOT EXISTS matches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_id  TEXT NOT NULL,
    invoice_id  TEXT NOT NULL,
    confidence  REAL NOT NULL,
    decision    TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (payment_id, invoice_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   TEXT NOT NULL,
    action      TEXT NOT NULL,
    payload     TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
