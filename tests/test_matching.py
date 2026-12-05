# FILE: tests/test_matching.py
# PURPOSE: Тесты сопоставления платежа и счёта.
# INPUT: фикстуры
# OUTPUT: pytest-результат
# DEPENDS: app.services.matching
# ACCEPTANCE: точная сумма — AUTO, две одинаковые — ASK_HUMAN
# TODO-VERIFY: нет

from datetime import UTC, datetime

from app.domain.enums import InvoiceStatus, MatchDecision
from app.domain.models import Invoice, Payment
from app.services.matching import (
    decide,
    match_payment,
    split_payment,
    to_cents,
)


def _payment(pid, amount, desc="some description"):
    return Payment(payment_id=pid, amount=amount, currency="RUB",
                   status="succeeded", description=desc, created_at=datetime.now(UTC))


def _invoice(iid, amount, desc, order_id=None):
    return Invoice(invoice_id=iid, tenant_id="test", amount=amount, currency="RUB",
                   status=InvoiceStatus.PENDING, description=desc,
                   expires_at=datetime.now(UTC), order_id=order_id)


def test_exact_description_auto(payments_fixture):
    payment = _payment("2f8c41", "40000.00", "Заказ A-1042, декабрь")
    invoices = [_invoice("inv-1", "40000.00", "Заказ A-1042 (2026-12)", "A-1042")]
    hypotheses = match_payment(payment, invoices)
    assert decide(hypotheses, 0.85) is MatchDecision.AUTO


def test_duplicate_amount_asks_human():
    payment = _payment("3a1b22", "40000.00", "оплата по счёту")
    invoices = [
        _invoice("inv-1", "40000.00", "Заказ A-1042"),
        _invoice("inv-2", "40000.00", "Заказ A-1043"),
    ]
    hypotheses = match_payment(payment, invoices)
    assert decide(hypotheses, 0.85) is MatchDecision.ASK_HUMAN


def test_sum_of_two_invoices():
    payment = _payment("4c7d33", "80000.00", "оплата двух счетов")
    invoices = [
        _invoice("inv-1", "40000.00", "Заказ A-1042"),
        _invoice("inv-2", "40000.00", "Заказ A-1043"),
        _invoice("inv-3", "12000.00", "Заказ A-1050"),
    ]
    splits = split_payment(payment, invoices)
    assert len(splits) == 2
    assert {s.invoice_id for s in splits} == {"inv-1", "inv-2"}
    assert decide(splits, 0.85) is MatchDecision.AUTO


def test_empty_description_low_confidence():
    payment = _payment("6a0b55", "40000.00", "")
    invoices = [_invoice("inv-1", "40000.00", "Заказ A-1042")]
    hypotheses = match_payment(payment, invoices)
    assert hypotheses
    assert hypotheses[0].confidence < 0.85


def test_partial_payment_no_match():
    payment = _payment("5e9f44", "12000.00", "частичная оплата")
    invoices = [_invoice("inv-1", "40000.00", "Заказ A-1042")]
    assert match_payment(payment, invoices) == []


def test_to_cents_handles_strings():
    assert to_cents("40000.00") == 4000000
    assert to_cents("40000") == 4000000
    assert to_cents("12.34") == 1234