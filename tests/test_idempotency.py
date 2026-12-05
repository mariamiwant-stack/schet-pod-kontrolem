# FILE: tests/test_idempotency.py
# PURPOSE: Тесты идемпотентности.
# INPUT: повторные вызовы
# OUTPUT: pytest-результат
# DEPENDS: app.services, app.storage
# ACCEPTANCE: повторный платёж не разносится дважды
# TODO-VERIFY: нет

from app.domain.enums import OrderStatus
from app.domain.models import Order
from app.storage.repositories import MatchRepository, OrderRepository, PaymentRepository


def _make_payment(conn):
    from datetime import UTC, datetime

    from app.domain.models import Payment

    PaymentRepository(conn).upsert(Payment(
        payment_id="p-1", amount="40000.00", currency="RUB", status="succeeded",
        description="оплата", created_at=datetime.now(UTC),
    ))


def test_same_payment_not_applied_twice(db_conn):

    repo = MatchRepository(db_conn)
    _make_payment(db_conn)
    repo.create("p-1", "inv-1", 0.9, "auto")
    repo.create("p-1", "inv-1", 0.9, "auto")
    matches = [m for m in repo.list_all() if m["payment_id"] == "p-1"]
    assert len(matches) == 1


def test_retry_after_timeout_keeps_single_match(db_conn):
    repo = MatchRepository(db_conn)
    repo.create("p-2", "inv-2", 0.95, "auto")
    repo.create("p-2", "inv-2", 0.95, "auto")
    assert len([m for m in repo.list_all() if m["payment_id"] == "p-2"]) == 1


def test_order_can_be_marked_paid_once(db_conn):
    order_repo = OrderRepository(db_conn)
    order = Order(order_id="A-1", tenant_id="test", client="К", amount="100.00",
                  currency="RUB", period="2026-12", status=OrderStatus.INVOICED)
    order_repo.add(order)
    order_repo.mark_paid("A-1", "p-1")
    order_repo.mark_paid("A-1", "p-1")
    updated = order_repo.get("A-1")
    assert updated.status is OrderStatus.PAID