"""Параметризованная таблица стоимостей по весу отправления (зона LOCAL).

Дополнение к основному набору unit-сценариев: граница 5 кг (включительно —
без надбавки) и шаг надбавки 50 за каждый полный или неполный килограмм
сверх 5 кг проверяются таблично через @pytest.mark.parametrize.
"""

import pytest

pytestmark = pytest.mark.unit

from app.domain.calculator import calculate_delivery
from app.domain.models import Order, Zone


def make_order(weight_kg: float, order_cost: float = 1000.0) -> Order:
    """Вспомогательный конструктор заказа для тестов."""
    return Order(order_id="ord-param", order_cost=order_cost, weight_kg=weight_kg)


class TestSurchargeBoundaries:
    """Границы веса: до 5 кг включительно базовый тариф, дальше 50 за кг."""

    @pytest.mark.parametrize(
        ("weight_kg", "expected_cost"),
        [
            pytest.param(0.001, 300, id="минимальный положительный вес"),
            pytest.param(5.0, 300, id="ровно 5 кг — надбавки нет"),
            pytest.param(5.01, 350, id="5.01 кг — надбавка за 1 кг"),
            pytest.param(6.0, 350, id="ровно 6 кг — один полный кг сверх"),
            pytest.param(6.01, 400, id="6.01 кг — надбавка за 2 кг"),
            pytest.param(29.99, 1550, id="29.99 кг — 25 неполных кг"),
            pytest.param(30.0, 1550, id="ровно 30 кг — верхняя граница"),
        ],
    )
    def test_weight_boundaries_local(self, weight_kg: float, expected_cost: int):
        """Таблица стоимостей зоны LOCAL при разных весах отправления."""
        offer = calculate_delivery(make_order(weight_kg), Zone.LOCAL)
        assert offer.available is True
        assert offer.cost == expected_cost
