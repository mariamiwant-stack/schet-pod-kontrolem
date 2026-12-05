# API

## Auth

- Admin API: `Authorization: Bearer <ADMIN_API_TOKEN>`.
- Tenant API: `Authorization: Bearer <tenant-key>`; tenant определяется ключом.
- Admin UI: `/login`, session cookie + CSRF header `X-CSRF-Token` for POST/PUT/DELETE.

## Admin

- `GET /admin/tenants`
- `GET /admin/orders?tenant_id=...`
- `GET /admin/matches?tenant_id=...`
- `POST /admin/tenants/{tenant_id}/keys` — ключ показывается один раз.
- `GET /admin/tenants/{tenant_id}/keys`
- `DELETE /admin/tenants/{tenant_id}/keys/{key_id}`
- `GET/PUT/DELETE /admin/tenants/{tenant_id}/llm`
- `POST /admin/tenants/{tenant_id}/llm/test`

## Tenant

- `GET /api/tenant/state`
- `POST /api/tenant/invoices` — JSON `{"text": "...", "recipient_tenant_id": "sfera"}`; header `Idempotency-Key`.
- `POST /api/tenant/sync`

## Demo (admin session)

- `GET /demo` — UI.
- `POST /demo/create` — JSON `text`, `tenant_id`, `recipient_tenant_id`; header `X-CSRF-Token`, `Idempotency-Key`.
- `GET /demo/state?tenant_id=...`
- `POST /demo/sync`
- `GET /demo/tools`

## Webhook

- `POST /webhook/yookassa` — IP allowlist, idempotency; no signature is invented.

## Errors

`{"error": "internal_error", "error_id": "..."}` for unhandled errors; no stack traces to clients.
