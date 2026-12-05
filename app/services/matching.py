# FILE: app/services/matching.py
# PURPOSE: Сопоставление платежа со счётом и оценка уверенности.
# INPUT: платёж и открытые счета
# OUTPUT: гипотеза или решение спросить человека
# DEPENDS: app.domain.models
# ACCEPTANCE: две одинаковые суммы дают ASK_HUMAN, точное описание даёт AUTO,
#            сумма двух счетов разносится на оба, пустое описание не даёт AUTO
# TODO-VERIFY: порог уверенности и веса признаков подтвердить на тестовых кейсах

from collections import Counter

from app.domain.enums import MatchDecision
from app.domain.models import Invoice, MatchHypothesis, Payment


def to_cents(amount: str) -> int:
    try:
        return round(float(amount) * 100)
    except (TypeError, ValueError):
        return 0


def normalize(text: str) -> str:
    return "".join(ch.lower() for ch in text if ch.isalnum())


def score_candidate(payment: Payment, invoice: Invoice) -> float:
    score = 0.0

    if payment.payment_id and invoice.payment_id and payment.payment_id == invoice.payment_id:
        return 1.0

    if payment.description and invoice.description:
        p_norm = normalize(payment.description)
        i_norm = normalize(invoice.description)
        if p_norm == i_norm:
            score += 0.7
        else:
            overlap = len(set(p_norm.split()) & set(i_norm.split()))
            if overlap >= 2:
                score += 0.5

    if invoice.order_id and any(tok in payment.description.lower() for tok in invoice.order_id.lower().split("-") if tok):
        score += 0.3

    if to_cents(payment.amount) == to_cents(invoice.amount):
        score += 0.55

    return min(score, 1.0)


def match_payment(payment: Payment, open_invoices: list[Invoice]) -> list[MatchHypothesis]:
    if not open_invoices:
        return []

    same_total = [i for i in open_invoices if to_cents(i.amount) == to_cents(payment.amount)]
    if len(same_total) == 1:
        inv = same_total[0]
        confidence = score_candidate(payment, inv)
        return [MatchHypothesis(invoice_id=inv.invoice_id, confidence=confidence,
                                reason="единственный счёт с суммой платежа")]

    if len(same_total) > 1:
        return [MatchHypothesis(invoice_id=inv.invoice_id, confidence=0.0,
                                reason="несколько счетов с одинаковой суммой") for inv in same_total]

    return []


def split_payment(payment: Payment, open_invoices: list[Invoice]) -> list[MatchHypothesis]:
    """Комбинаторный разбор платежа на сумму двух открытых счетов."""
    target = to_cents(payment.amount)
    invoices = [i for i in open_invoices if not i.payment_id]
    for i in range(len(invoices)):
        for j in range(i + 1, len(invoices)):
            if to_cents(invoices[i].amount) + to_cents(invoices[j].amount) == target:
                return [
                    MatchHypothesis(invoice_id=invoices[i].invoice_id, confidence=0.99,
                                    reason="сумма двух счетов", split=True),
                    MatchHypothesis(invoice_id=invoices[j].invoice_id, confidence=0.99,
                                    reason="сумма двух счетов", split=True),
                ]
    return []


def decide(hypotheses: list[MatchHypothesis], min_confidence: float) -> MatchDecision:
    if not hypotheses:
        return MatchDecision.NO_MATCH
    if len(hypotheses) == 1 and hypotheses[0].confidence >= min_confidence:
        return MatchDecision.AUTO
    if len(hypotheses) == 2 and all(h.confidence >= min_confidence for h in hypotheses) and hypotheses[0].split:
        return MatchDecision.AUTO
    seen: Counter[str] = Counter()
    for h in hypotheses:
        if h.confidence >= min_confidence:
            seen[h.reason] += 1
    if seen and all(v == 1 for v in seen.values()):
        return MatchDecision.AUTO
    return MatchDecision.ASK_HUMAN