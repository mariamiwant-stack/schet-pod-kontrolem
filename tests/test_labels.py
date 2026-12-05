from app.domain.labels import (
    invoice_status_label,
    match_decision_label,
    order_status_label,
    payment_status_label,
)


def test_russian_labels() -> None:
    assert order_status_label("paid") == "Оплачен"
    assert order_status_label("pending") == "Ожидает оплаты"
    assert order_status_label("invoiced") == "Счёт выставлен"
    assert invoice_status_label("pending") == "Ожидает оплаты"
    assert invoice_status_label("succeeded") == "Оплачен"
    assert payment_status_label("succeeded") == "Успешен"
    assert match_decision_label("ask_human") == "Вопрос человеку"
