"""Unit-тесты доменного калькулятора доставки (сценарии U1–U6).

Unit-уровень: чистая бизнес-логика в изоляции — без HTTP, без FastAPI,
без Geo Service. Зона передаётся в калькулятор напрямую как аргумент.
"""

import pytest

pytestmark = pytest.mark.unit

from app.domain.calculator import calculate_delivery
from app.domain.models import Order, OrderItem, Zone


def make_order(weight_kg: float, order_cost: float = 1000.0, items=()):
    """Вспомогательный конструктор заказа для тестов."""
    return Order(
        order_id="ord-unit",
        order_cost=order_cost,
        weight_kg=weight_kg,
        items=tuple(items),
    )


class TestBaseTariff:
    """U1–U2: базовый тариф зависит только от зоны доставки."""

    def test_u1_local_base_tariff_no_surcharge(self):
        """U1: LOCAL, вес 4 кг (до 5 кг включительно) — базовый тариф 300, надбавки нет."""
        offer = calculate_delivery(make_order(weight_kg=4.0), Zone.LOCAL)

        assert offer.available is True
        assert offer.cost == 300
        assert offer.reason is None

    def test_u2_base_tariff_depends_on_zone(self):
        """U2: один и тот же заказ, разные зоны — 300 / 500 / 800."""
        expected = [
            (Zone.LOCAL, 300),
            (Zone.REGIONAL, 500),
            (Zone.REMOTE, 800),
        ]
        for zone, tariff in expected:
            offer = calculate_delivery(make_order(weight_kg=3.0), zone)
            assert offer.available is True
            assert offer.cost == tariff, f"зона {zone}: ожидался тариф {tariff}"
