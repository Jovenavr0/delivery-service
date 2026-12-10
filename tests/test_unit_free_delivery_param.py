"""Параметризованная таблица порогов бесплатной доставки по зонам.

Бесплатная доставка зависит от стоимости ЗАКАЗА и зоны:
от 5000 включительно для LOCAL и от 8000 включительно для REGIONAL.
Порог проверяется с двух сторон (чуть ниже — платно, ровно — бесплатно).
Для REMOTE бесплатной доставки нет при любой стоимости заказа.
"""

import pytest

pytestmark = pytest.mark.unit

from app.domain.calculator import calculate_delivery
from app.domain.models import Order, Zone


def make_order(order_cost: float) -> Order:
    """Заказ 2 кг — без надбавки, чтобы изолировать влияние стоимости."""
    return Order(order_id="ord-param", order_cost=order_cost, weight_kg=2.0)


class TestFreeDeliveryThresholds:
    """Пороги 5000 / 8000 включительно, REMOTE — никогда."""

    @pytest.mark.parametrize(
        ("order_cost", "zone", "expected_cost"),
        [
            pytest.param(4999.99, Zone.LOCAL, 300, id="LOCAL чуть ниже порога — платно"),
            pytest.param(5000.0, Zone.LOCAL, 0, id="LOCAL ровно порог — бесплатно"),
            pytest.param(5000.01, Zone.LOCAL, 0, id="LOCAL чуть выше порога — бесплатно"),
            pytest.param(7999.99, Zone.REGIONAL, 500, id="REGIONAL чуть ниже порога — платно"),
            pytest.param(8000.0, Zone.REGIONAL, 0, id="REGIONAL ровно порог — бесплатно"),
            pytest.param(9999.99, Zone.REMOTE, 800, id="REMOTE дорогой заказ — всё равно платно"),
            pytest.param(1000000.0, Zone.REMOTE, 800, id="REMOTE очень дорогой заказ — платно"),
        ],
    )
    def test_free_delivery_thresholds(self, order_cost: float, zone: Zone, expected_cost: int):
        """Бесплатная доставка включительно от порога, для REMOTE — никогда."""
        offer = calculate_delivery(make_order(order_cost), zone)
        assert offer.available is True
        assert offer.cost == expected_cost
