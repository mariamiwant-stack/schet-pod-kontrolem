# FILE: app/services/registry.py
# PURPOSE: Реестр заказов: создание, поиск открытых, закрытие.
# INPUT: данные заказа или платежа
# OUTPUT: записи реестра
# DEPENDS: app.storage.repositories
# ACCEPTANCE: заказ создаётся вместе со счётом и закрывается при оплате
# TODO-VERIFY: нет

from app.domain.models import Order
from app.storage.repositories import OrderRepository


def add_order(repo: OrderRepository, order: Order) -> Order:
    repo.add(order)
    return order


def find_open_orders(repo: OrderRepository, tenant_id: str) -> list[Order]:
    return repo.list_open(tenant_id)


def mark_paid(repo: OrderRepository, order_id: str, payment_id: str) -> None:
    repo.mark_paid(order_id, payment_id)