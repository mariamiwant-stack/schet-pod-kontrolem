-- Production-миграция: tenant-scoped платежи/матчи, получатели, ключи, LLM, идемпотентность.

CREATE TABLE IF NOT EXISTS tenant_api_keys (
    id          TEXT PRIMARY KEY,
    tenant_id   TEXT NOT NULL,
    key_hash    TEXT NOT NULL UNIQUE,
    key_prefix  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at  TEXT,
    last_used_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_tenant_api_keys_tenant
    ON tenant_api_keys (tenant_id, revoked_at);

CREATE TABLE IF NOT EXISTS tenant_llm_settings (
    tenant_id        TEXT PRIMARY KEY,
    provider         TEXT NOT NULL,
    base_url         TEXT,
    model            TEXT,
    encrypted_api_key TEXT NOT NULL,
    key_last4        TEXT NOT NULL,
    extra_json       TEXT,
    status           TEXT NOT NULL DEFAULT 'unchecked',
    updated_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reminder_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   TEXT NOT NULL,
    order_id    TEXT NOT NULL,
    day         INTEGER NOT NULL,
    sent_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (tenant_id, order_id, day)
);

CREATE TABLE IF NOT EXISTS webhook_events (
    event_id    TEXT PRIMARY KEY,
    received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    tenant_id   TEXT NOT NULL,
    key         TEXT NOT NULL,
    order_id    TEXT,
    invoice_id  TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (tenant_id, key)
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_orders_recipient
    ON orders (recipient_tenant_id);
CREATE INDEX IF NOT EXISTS idx_invoices_recipient
    ON invoices (recipient_tenant_id);
CREATE INDEX IF NOT EXISTS idx_payments_tenant
    ON payments (tenant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_matches_tenant
    ON matches (tenant_id, payment_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_matches_tenant_unique
    ON matches (tenant_id, payment_id, invoice_id);
CREATE INDEX IF NOT EXISTS idx_reminder_log_lookup
    ON reminder_log (tenant_id, order_id, day);
