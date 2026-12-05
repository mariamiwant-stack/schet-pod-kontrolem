# FILE: app/scheduler/jobs.py
# PURPOSE: Периодические задачи: опрос платежей, напоминания, перевыпуск счетов.
# INPUT: расписание из конфига
# OUTPUT: записи в реестр и сообщения
# DEPENDS: apscheduler, app.services.*
# ACCEPTANCE: задачи запускаются и не дублируют операции
# TODO-VERIFY: нет

import logging
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.channels.telegram import build_telegram_notifier
from app.config import TenantRegistry
from app.domain.enums import InvoiceStatus, OrderStatus
from app.domain.errors import ConfigError
from app.llm.provider import build_provider
from app.llm.service import build_reminder_text
from app.mcp.client import FakeMCPClient, MCPClient
from app.services import invoices as invoice_service
from app.services import payments as payments_service
from app.services import reminders as reminders_service
from app.services.matching import decide, match_payment, split_payment
from app.storage.db import get_connection
from app.storage.repositories import (
    AuditRepository,
    InvoiceRepository,
    MatchRepository,
    OrderRepository,
    PaymentRepository,
    ReminderLogRepository,
)

logger = logging.getLogger("scheduler")


def _mcp_from_settings(settings, tenant: dict):
    token_ref = tenant.get("credentials", {}).get("mcp_token_ref", "env:MCP_TOKEN")
    token = ""
    if token_ref.startswith("env:"):
        token = getattr(settings, token_ref[4:].lower(), "") or ""
    if token:
        return MCPClient(settings.mcp_base_url, token)
    if settings.app_env == "production":
        raise ConfigError(f"production: не задан токен для тенанта {tenant.get('tenant_id')}")
    return FakeMCPClient()


async def poll_payments(settings, registry: TenantRegistry) -> None:
    conn = get_connection(settings.db_path)
    payments_repo = PaymentRepository(conn)
    invoice_repo = InvoiceRepository(conn)
    match_repo = MatchRepository(conn)
    audit = AuditRepository(conn)
    order_repo = OrderRepository(conn)
    now = datetime.now(UTC)
    date_from = now - timedelta(days=30)

    for tenant_id, tenant in registry.all().items():
        mcp = _mcp_from_settings(settings, tenant)
        try:
            payments = await payments_service.list_payments(
                date_from, now, mcp, tenant_id=tenant_id
            )
            for pay in payments:
                payments_repo.upsert(pay)
            open_invoices = invoice_repo.list_open(tenant_id)
            for payment in payments:
                if payment.status.value != "succeeded":
                    continue
                if not open_invoices:
                    continue
                if match_repo.exists_for_payment(payment.payment_id, tenant_id):
                    continue
                hypotheses = match_payment(payment, open_invoices)
                if not hypotheses:
                    hypotheses = split_payment(payment, open_invoices)
                decision = decide(hypotheses, tenant.get("matching", {}).get("min_confidence", 0.85))
                for h in hypotheses or []:
                    match_repo.create(payment.payment_id, h.invoice_id, h.confidence,
                                      decision.value, tenant_id=tenant_id)
                audit.log(tenant_id, "payment_matched",
                          f"{payment.payment_id} -> {decision.value} "
                          f"({[h.invoice_id for h in hypotheses]})")
                if decision.value == "auto":
                    for h in hypotheses or []:
                        invoice = invoice_repo.get(h.invoice_id)
                        if invoice.order_id:
                            order_repo.mark_paid(invoice.order_id, payment.payment_id)
        except Exception:
            logger.exception("poll_payments: %s", tenant_id)
        finally:
            await mcp.aclose()
    conn.close()


async def send_reminders(settings, registry: TenantRegistry) -> None:
    conn = get_connection(settings.db_path)
    order_repo = OrderRepository(conn)
    invoice_repo = InvoiceRepository(conn)
    audit = AuditRepository(conn)
    reminder_repo = ReminderLogRepository(conn)
    notifier = build_telegram_notifier(settings.telegram_bot_token, settings.telegram_chat_id)
    now = datetime.now(UTC)
    try:
        for tenant_id, tenant in registry.all().items():
            provider = build_provider(
                settings.llm_provider, settings.llm_api_key, settings.llm_base_url
            )
            model = settings.llm_model or "deepseek-chat"
            for order in order_repo.list_open(tenant_id):
                if order.status.value in ("paid", "disputed"):
                    continue
                invoice = None
                if order.invoice_id:
                    try:
                        invoice = invoice_repo.get(order.invoice_id)
                    except Exception:  # noqa: BLE001
                        invoice = None
                if invoice is None:
                    continue
                days_left = (invoice.expires_at - now).days
                reminder_day = reminders_service.next_reminder_day(tenant, days_left)
                if reminder_day is None:
                    continue
                if reminder_repo.was_sent(tenant_id, order.order_id, reminder_day):
                    continue
                text = await build_reminder_text(
                    order, tenant, days_left, provider, model
                )
                sent = await notifier.send(text, settings.telegram_chat_id)
                if sent:
                    reminder_repo.mark_sent(tenant_id, order.order_id, reminder_day)
                    audit.log(tenant_id, "reminder_sent", order.order_id)
                else:
                    logger.warning("reminder failed: tenant=%s order=%s", tenant_id, order.order_id)
    finally:
        conn.close()


async def reissue_expired(settings, registry: TenantRegistry) -> None:
    conn = get_connection(settings.db_path)
    order_repo = OrderRepository(conn)
    invoice_repo = InvoiceRepository(conn)
    now = datetime.now(UTC)
    for tenant_id, tenant in registry.all().items():
        mcp = _mcp_from_settings(settings, tenant)
        try:
            for invoice in invoice_repo.list_open(tenant_id):
                if invoice.expires_at <= now:
                    if invoice.status is InvoiceStatus.SUCCEEDED:
                        continue
                    if not invoice.order_id:
                        continue
                    order = order_repo.get(invoice.order_id)
                    if order.status.value in ("paid", "disputed"):
                        continue
                    invoice.status = InvoiceStatus.CANCELED
                    invoice_repo.upsert(invoice)
                    new_invoice = await invoice_service.reissue_expired(invoice, order, tenant, mcp)
                    invoice_repo.upsert(new_invoice)
                    order_repo.update_status(order.order_id, OrderStatus.INVOICED.value)
        except Exception:
            logger.exception("reissue_expired: %s", tenant_id)
        finally:
            await mcp.aclose()
    conn.close()


def start_scheduler(settings, registry: TenantRegistry) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        lambda: None, "interval", minutes=1, id="_keepalive",
        max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        poll_payments, CronTrigger(minute="*/10"),
        args=[settings, registry], id="poll_payments",
        max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        send_reminders, CronTrigger(minute="*/15"),
        args=[settings, registry], id="send_reminders",
        max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        reissue_expired, CronTrigger(hour=6, minute=0),
        args=[settings, registry], id="reissue_expired",
        max_instances=1, coalesce=True,
    )
    return scheduler
