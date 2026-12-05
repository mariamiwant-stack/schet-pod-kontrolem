# Deployment

## 1. Prepare secrets

Generate independent secrets, do not reuse demo values:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"   # ADMIN_API_TOKEN
python -c "import secrets; print(secrets.token_urlsafe(48))"   # ADMIN_SESSION_SECRET
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Put them into `.env.production` (never commit):

```env
APP_ENV=production
DEBUG=false
DEMO_ENABLED=false
SCHEDULER_ENABLED=true
ADMIN_API_TOKEN=...
ADMIN_SESSION_SECRET=...
APP_ENCRYPTION_KEY=...
ALLOWED_HOSTS=example.com
SECURE_COOKIES=true
WEBHOOK_IP_ALLOWLIST=<official YooKassa ranges>
MCP_TOKEN=...
MCP_TOKEN_B=...
DB_PATH=/app/data/app.db
CONFIG_DIR=config
```

`APP_ENV=production` fails fast if admin token, session secret or encryption key is missing, if `DEBUG=true`, or if `DEMO_ENABLED=true`.

## 2. Run

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
curl http://127.0.0.1:8000/health
```

The container runs as a non-root user, has a healthcheck and a read-only root filesystem; SQLite data lives in the `app_data` volume.

## 3. Single-instance constraint

SQLite with WAL is used for one application instance. For horizontal scaling, move repositories to Postgres and replace the in-memory rate limiter with Redis.

## 4. Backup

```bash
sqlite3 /app/data/app.db ".backup '/app/data/backup-$(date +%F).db'"
```

Keep backups outside the container and test restore regularly.

## 5. Admin

Open `/login`, enter `ADMIN_API_TOKEN`. Configure tenant LLM keys at `/settings/llm` or via `/admin/tenants/{tenant_id}/llm`.

## 6. Keys

See `docs/KEY_ROTATION.md`. The repository must contain no real keys.
