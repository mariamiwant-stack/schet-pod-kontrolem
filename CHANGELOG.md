# Changelog

## v1.0.0

- Auth: admin token/session/CSRF, tenant API keys.
- Tenant isolation: `tenant_id` for payments/matches, explicit `recipient_tenant_id`.
- Webhook: IP allowlist, idempotency, MCP re-check.
- Scheduler: lifespan start, no fake in production, reminder dedupe, safe reissue.
- Idempotency: `Idempotency-Key` for invoice creation.
- LLM: OpenAI-compatible, YandexGPT, GigaChat, Anthropic, custom; encrypted per-tenant keys; `/settings/llm`.
- Production: non-root Docker, healthcheck, CI, CodeQL, Dependabot, docs.

## 0.1.0

- MCP invoices/payments, DeepSeek parsing, two tenants, demo UI, tests.
