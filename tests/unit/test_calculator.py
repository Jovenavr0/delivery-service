"""Unit-тесты доменного калькулятора доставки (сценарии U1–U6).

Unit-уровень: чистая бизнес-логика в изоляции — без HTTP, без FastAPI,
без Geo Service. Зона передаётся в калькулятор напрямую как аргумент.

Нумерация сценариев соответствует финальной таблице отчёта (черновик ПР6):
U1 — допустимые границы веса, U2 — тариф по зонам, U3 — недопустимый вес,
U4 — бесплатные доставки, U5 — надбавка за вес, U6 — PICKUP_ONLY.
"""

import pytest

pytestmark = pytest.mark.unit

from app.domain.calculator import calculate_delivery
from app.domain.models import Order, OrderItem, RefusalReason, Zone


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

    def test_u1_valid_weight_boundaries_calculated(self):
        """U1: LOCAL, вес 4, 5 и 30 кг — стоимость рассчитывается.

        4 и 5 кг — базовый тариф без надбавки (до 5 кг включительно),
        30 кг — допустимая верхняя граница: 300 + 25 * 50 = 1550.
        """
        assert calculate_delivery(make_order(weight_kg=4.0), Zone.LOCAL).cost == 300
        assert calculate_delivery(make_order(weight_kg=5.0), Zone.LOCAL).cost == 300
        assert calculate_delivery(make_order(weight_kg=30.0), Zone.LOCAL).cost == 300 + 25 * 50

    def test_u2_base_tariff_depends_on_zone(self):
        """U2: один и тот же заказ (3 кг), разные зоны — 300 / 500 / 800."""
        expected = [
            (Zone.LOCAL, 300),
            (Zone.REGIONAL, 500),
            (Zone.REMOTE, 800),
        ]
        for zone, tariff in expected:
            offer = calculate_delivery(make_order(weight_kg=3.0), zone)
            assert offer.available is True
            assert offer.cost == tariff, f"зона {zone}: ожидался тариф {tariff}"


class TestWeightLimits:
    """U3: недопустимые границы веса — отказ с понятной причиной."""

    def test_u3_non_positive_weight_refused(self):
        """U3: вес -1 и 0 кг — отказ «вес должен быть больше нуля»."""
        for weight in (-1.0, 0.0):
            offer = calculate_delivery(make_order(weight_kg=weight), Zone.LOCAL)
            assert offer.available is False
            assert offer.reason == RefusalReason.WEIGHT_MUST_BE_POSITIVE
            assert offer.cost is None

    def test_u3_over_max_weight_refused(self):
        """U3: вес 30.01 и 31 кг — отказ «вес не должен быть больше 30»."""
        for weight in (30.01, 31.0):
            offer = calculate_delivery(make_order(weight_kg=weight), Zone.LOCAL)
            assert offer.available is False
            assert offer.reason == RefusalReason.WEIGHT_EXCEEDS_MAX
            assert offer.cost is None


class TestFreeDelivery:
    """U4: бесплатная доставка зависит от стоимости ЗАКАЗА и зоны."""

    def test_u4_local_free_from_5000_inclusive(self):
        """LOCAL, стоимость заказа ровно 5000 — доставка бесплатная (порог включительно)."""
        offer = calculate_delivery(make_order(weight_kg=2.0, order_cost=5000), Zone.LOCAL)
        assert offer.available is True
        assert offer.cost == 0

    def test_u4_local_below_threshold_paid(self):
        """LOCAL, 4999 — ещё платная доставка, базовый тариф."""
        offer = calculate_delivery(make_order(weight_kg=2.0, order_cost=4999), Zone.LOCAL)
        assert offer.available is True
        assert offer.cost == 300

    def test_u4_regional_free_from_8000_inclusive(self):
        """REGIONAL, стоимость заказа ровно 8000 — бесплатная доставка."""
        offer = calculate_delivery(make_order(weight_kg=2.0, order_cost=8000), Zone.REGIONAL)
        assert offer.available is True
        assert offer.cost == 0

    def test_u4_regional_below_threshold_paid(self):
        """REGIONAL, 7999.99 — платная доставка."""
        offer = calculate_delivery(make_order(weight_kg=2.0, order_cost=7999.99), Zone.REGIONAL)
        assert offer.available is True
        assert offer.cost == 500

    def test_u4_remote_never_free(self):
        """REMOTE: бесплатной доставки нет даже при очень дорогом заказе."""
        offer = calculate_delivery(make_order(weight_kg=2.0, order_cost=100000), Zone.REMOTE)
        assert offer.available is True
        assert offer.cost == 800

    def test_u4_free_delivery_covers_surcharge(self):
        """LOCAL, 10 кг (есть надбавка), заказ 6000 — бесплатная, надбавка не начисляется."""
        offer = calculate_delivery(make_order(weight_kg=10.0, order_cost=6000), Zone.LOCAL)
        assert offer.available is True
        assert offer.cost == 0


class TestWeightSurcharge:
    """U5: надбавка 50 за каждый полный или неполный кг сверх 5 кг."""

    def test_u5_surcharge_full_kg_above_5(self):
        """LOCAL, 8 кг: 300 + 3 * 50 = 450."""
        offer = calculate_delivery(make_order(weight_kg=8.0), Zone.LOCAL)
        assert offer.available is True
        assert offer.cost == 300 + 3 * 50

    def test_u5_surcharge_partial_kg_counts_as_full(self):
        """LOCAL, 6.2 кг: неполный кг считается как полный → 300 + 2 * 50 = 400."""
        offer = calculate_delivery(make_order(weight_kg=6.2), Zone.LOCAL)
        assert offer.available is True
        assert offer.cost == 300 + 2 * 50

    def test_u5_boundary_5kg_exact_no_surcharge(self):
        """Граница: ровно 5 кг включительно — базовый тариф без надбавки."""
        offer = calculate_delivery(make_order(weight_kg=5.0), Zone.LOCAL)
        assert offer.cost == 300

    def test_u5_boundary_5kg_and_100g(self):
        """Граница: 5.1 кг — уже 1 неполный кг сверх нормы → 300 + 50."""
        offer = calculate_delivery(make_order(weight_kg=5.1), Zone.LOCAL)
        assert offer.cost == 350


class TestPickupOnly:
    """U6: товар с признаком PICKUP_ONLY делает доставку заказа невозможной."""

    def test_u6_pickup_only_item_refused(self):
        """Один товар с pickup_only=True — отказ, стоимость не рассчитывается."""
        items = [OrderItem(name="диван", pickup_only=True)]
        offer = calculate_delivery(make_order(weight_kg=2.0, items=items), Zone.LOCAL)
        assert offer.available is False
        assert offer.reason == RefusalReason.PICKUP_ONLY_ITEM
        assert offer.cost is None

    def test_u6_one_pickup_item_among_normal_refused(self):
        """PICKUP_ONLY среди обычных товаров — весь заказ недоступен для доставки."""
        items = [
            OrderItem(name="книга", pickup_only=False),
            OrderItem(name="стол", pickup_only=True),
        ]
        offer = calculate_delivery(make_order(weight_kg=2.0, items=items), Zone.LOCAL)
        assert offer.available is False
        assert offer.reason == RefusalReason.PICKUP_ONLY_ITEM

    def test_u6_items_without_pickup_are_deliverable(self):
        """Все товары обычные — расчёт выполняется."""
        items = [OrderItem(name="книга"), OrderItem(name="ноутбук")]
        offer = calculate_delivery(make_order(weight_kg=2.0, items=items), Zone.LOCAL)
        assert offer.available is True
        assert offer.cost == 300

    def test_u6_calculated_costs_are_never_negative(self):
        """Стоимость доставки неотрицательна во всех рассчитанных сценариях."""
        cases = [
            (1.0, 100, Zone.LOCAL),
            (7.5, 100, Zone.REGIONAL),
            (30.0, 100, Zone.REMOTE),
            (0.5, 4999, Zone.LOCAL),
        ]
        for weight, cost_order, zone in cases:
            offer = calculate_delivery(make_order(weight_kg=weight, order_cost=cost_order), zone)
            if offer.available:
                assert offer.cost >= 0
