# FILE: app/main.py
# PURPOSE: Точка входа FastAPI: приложение, middleware, auth, маршруты.
# INPUT: настройки из app.settings
# OUTPUT: объект FastAPI
# DEPENDS: fastapi, starlette, app.api.*, app.security.*, app.storage.db
# ACCEPTANCE: uvicorn поднимается; /health 200; /demo требует admin-сессию.

import logging
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import (
    routes_admin,
    routes_auth,
    routes_demo,
    routes_health,
    routes_tenant,
    routes_webhook,
)
from app.security.middleware import (
    BodyLimitMiddleware,
    RequestIDMiddleware,
    SecurityHeadersMiddleware,
    configure_logging,
)
from app.storage.db import init_db

logger = logging.getLogger("app")


def create_app() -> FastAPI:
    from app.config import TenantRegistry
    from app.settings import get_settings

    settings = get_settings()
    configure_logging(settings.log_level)
    init_db(settings.db_path)
    TenantRegistry(settings.config_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        scheduler = None
        if settings.scheduler_enabled:
            from app.scheduler.jobs import start_scheduler
            logger.info("scheduler enabled: starting")
            scheduler = start_scheduler(settings, TenantRegistry(settings.config_dir))
            scheduler.start()
            logger.info("scheduler started")
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown(wait=False)

    app = FastAPI(title="Счёт под контролем", lifespan=lifespan)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.admin_session_secret or "dev-only-change-me",
        same_site="lax",
        https_only=settings.secure_cookies,
    )
    if settings.allowed_hosts and settings.allowed_hosts != "*":
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=[h.strip() for h in settings.allowed_hosts.split(",") if h.strip()],
        )
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIDMiddleware)

    @app.exception_handler(Exception)
    async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        error_id = getattr(request.state, "request_id", uuid4().hex)
        logger.exception("unhandled error %s: %s", error_id, exc)
        return JSONResponse(
            {"error": "internal_error", "error_id": error_id},
            status_code=500,
        )

    app.include_router(routes_health.router)
    app.include_router(routes_auth.router)
    app.include_router(routes_webhook.router)
    app.include_router(routes_admin.router)
    app.include_router(routes_tenant.router)
    app.include_router(routes_demo.router)
    return app


app = create_app()
