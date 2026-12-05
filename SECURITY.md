# Security

## Auth

- Admin UI: `ADMIN_API_TOKEN` + signed HttpOnly session + CSRF.
- Admin API: `Authorization: Bearer <ADMIN_API_TOKEN>`.
- Tenant API: per-tenant keys, stored as SHA-256 hashes; the plaintext key is shown once.
- No SSO. Tenant admin = holder of a tenant key.

## Secrets

- `.env` is local and ignored by Git.
- Production uses environment variables / secret manager.
- Per-tenant LLM keys are encrypted with `APP_ENCRYPTION_KEY` (Fernet).
- Never commit `.env`, `data/*.db`, logs or screenshots with keys.

## Isolation

- Orders and invoices are scoped by `tenant_id`.
- Payments, matches, reminders and webhook events are scoped by `tenant_id`.
- Tenant API derives `tenant_id` from the key, never from request body.
- “Incoming” invoices use explicit `recipient_tenant_id`; name matching is removed.

## Webhook

- YooKassa does not sign webhooks; use `WEBHOOK_IP_ALLOWLIST` with official IP ranges.
- Events are idempotent via `webhook_events`.
- Payment/invoice state is re-checked via MCP before changing the registry.
- Production without an allowlist rejects webhook requests.

## Reporting

Do not open a public issue for a vulnerability. Rotate affected keys and contact the maintainers privately.
