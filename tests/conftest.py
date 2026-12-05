# FILE: tests/conftest.py
# PURPOSE: Общие фикстуры тестов.
# INPUT: нет
# OUTPUT: фикстуры pytest
# DEPENDS: pytest
# ACCEPTANCE: фикстуры доступны во всех тестах
# TODO-VERIFY: нет

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.domain.enums import InvoiceStatus, PaymentStatus
from app.domain.models import Invoice, Order, Payment


@pytest.fixture
def payments_fixture() -> list[dict]:
    path = Path(__file__).parent / "fixtures" / "payments.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def tenant() -> dict:
    return {
        "tenant_id": "test",
        "terms_days": 30,
        "tone": "formal",
        "matching": {"min_confidence": 0.85},
        "escalation": {"amount_threshold": 150000, "days_overdue": 14},
    }


@pytest.fixture
def order() -> Order:
    return Order(
        order_id="A-1042", tenant_id="test", client="Ромашка",
        amount="40000.00", currency="RUB", period="2026-12", status="new",
    )


@pytest.fixture
def invoice() -> Invoice:
    return Invoice(
        invoice_id="inv-1", tenant_id="test", amount="40000.00", currency="RUB",
        status=InvoiceStatus.PENDING, description="Заказ A-1042 (2026-12)",
        expires_at=datetime.now(UTC) + timedelta(days=30), order_id="A-1042",
    )


@pytest.fixture
def payment() -> Payment:
    return Payment(
        payment_id="2f8c41", amount="40000.00", currency="RUB",
        status=PaymentStatus.SUCCEEDED, description="Заказ A-1042, декабрь",
        created_at=datetime.now(UTC),
    )


@pytest.fixture
def db_conn(tmp_path):
    from app.storage.db import get_connection, init_db

    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    conn = get_connection(db_path)
    yield conn
    conn.close()