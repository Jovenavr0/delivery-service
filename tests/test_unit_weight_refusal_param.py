"""Параметризованная таблица отказов по весу отправления.

Вес вне допустимого диапазона (0; 30] кг — отказ с машиночитаемой причиной
и без цены. Нулевой, отрицательный и превышающий максимум вес проверяются
таблично через @pytest.mark.parametrize.
"""

import pytest

pytestmark = pytest.mark.unit

from app.domain.calculator import calculate_delivery
from app.domain.models import Order, RefusalReason, Zone


def make_order(weight_kg: float) -> Order:
    """Вспомогательный конструктор заказа для тестов."""
    return Order(order_id="ord-param", order_cost=1000.0, weight_kg=weight_kg)


class TestWeightRefusalBoundaries:
    """Отказы на границах веса: ноль, отрицательные значения, свыше 30 кг."""

    @pytest.mark.parametrize(
        ("weight_kg", "expected_reason"),
        [
            pytest.param(0.0, RefusalReason.WEIGHT_MUST_BE_POSITIVE, id="ноль"),
            pytest.param(-0.5, RefusalReason.WEIGHT_MUST_BE_POSITIVE, id="чуть меньше нуля"),
            pytest.param(-12.0, RefusalReason.WEIGHT_MUST_BE_POSITIVE, id="отрицательный вес"),
            pytest.param(30.001, RefusalReason.WEIGHT_EXCEEDS_MAX, id="чуть выше максимума"),
            pytest.param(100.0, RefusalReason.WEIGHT_EXCEEDS_MAX, id="явно больше максимума"),
        ],
    )
    def test_weight_refusal(self, weight_kg: float, expected_reason: RefusalReason):
        """Вес вне (0; 30] кг — отказ с причиной и без рассчитанной цены."""
        offer = calculate_delivery(make_order(weight_kg), Zone.LOCAL)
        assert offer.available is False
        assert offer.reason == expected_reason
        assert offer.cost is None
