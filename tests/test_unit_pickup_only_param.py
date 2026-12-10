"""Параметризованный отказ PICKUP_ONLY: зона и вес не важны.

Наличие хотя бы одного товара с признаком pickup_only запрещает доставку
всего заказа. Отказ проверяется для всех трёх зон и нескольких весов —
результат не должен зависеть ни от зоны Geo Service, ни от веса, ни от
стоимости заказа (бесплатная доставка не «спасает» самовывозный товар).
"""

import pytest

pytestmark = pytest.mark.unit

from app.domain.calculator import calculate_delivery
from app.domain.models import Order, OrderItem, RefusalReason, Zone

PICKUP_ONLY_ITEMS = (OrderItem(name="диван", pickup_only=True),)


def make_order(weight_kg: float, order_cost: float = 1000.0, items=()) -> Order:
    """Вспомогательный конструктор заказа для тестов."""
    return Order(
        order_id="ord-param",
        order_cost=order_cost,
        weight_kg=weight_kg,
        items=tuple(items),
    )


class TestPickupOnlyRefusal:
    """Отказ PICKUP_ONLY_ITEM не зависит от зоны и веса отправления."""

    @pytest.mark.parametrize(
        ("zone", "weight_kg"),
        [
            (Zone.LOCAL, 1.0),
            (Zone.LOCAL, 30.0),
            (Zone.REGIONAL, 1.0),
            (Zone.REGIONAL, 30.0),
            (Zone.REMOTE, 1.0),
            (Zone.REMOTE, 30.0),
        ],
    )
    def test_refusal_independent_of_zone_and_weight(self, zone: Zone, weight_kg: float):
        """Один самовывозный товар — отказ во всех зонах и при любом весе."""
        offer = calculate_delivery(
            make_order(weight_kg, items=PICKUP_ONLY_ITEMS), zone
        )
        assert offer.available is False
        assert offer.reason == RefusalReason.PICKUP_ONLY_ITEM
        assert offer.cost is None

    def test_one_pickup_only_among_many_refuses_whole_order(self):
        """Достаточно одного самовывозного товара среди обычных — отказ."""
        items = (
            OrderItem(name="книга", pickup_only=False),
            OrderItem(name="стол", pickup_only=True),
            OrderItem(name="ручка", pickup_only=False),
        )
        offer = calculate_delivery(make_order(3.0, items=items), Zone.LOCAL)
        assert offer.available is False
        assert offer.reason == RefusalReason.PICKUP_ONLY_ITEM

    def test_free_delivery_threshold_does_not_save_pickup_only(self):
        """Дорогой заказ (бесплатная доставка) не отменяет отказ PICKUP_ONLY."""
        offer = calculate_delivery(
            make_order(2.0, order_cost=9000, items=PICKUP_ONLY_ITEMS), Zone.LOCAL
        )
        assert offer.available is False
        assert offer.reason == RefusalReason.PICKUP_ONLY_ITEM
