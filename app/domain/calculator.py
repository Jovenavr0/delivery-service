"""Чистая доменная логика: расчёт стоимости доставки.

Правила варианта 3:
- вес отправления в (0; 30] кг;
- до 5 кг включительно применяется базовый тариф зоны;
- свыше 5 кг — надбавка 50 за каждый полный или неполный килограмм;
- стоимость доставки неотрицательна.
"""

import math

from app.domain.models import DeliveryOffer, Order, OrderItem, RefusalReason, Zone

BASE_TARIFF = {
    Zone.LOCAL: 300,
    Zone.REGIONAL: 500,
    Zone.REMOTE: 800,
}

SURCHARGE_THRESHOLD_KG = 5.0
SURCHARGE_PER_KG = 50
MAX_WEIGHT_KG = 30.0

# Порог стоимости ЗАКАЗА для бесплатной доставки. Для REMOTE порога нет:
# бесплатная доставка не предоставляется независимо от стоимости заказа.
FREE_DELIVERY_THRESHOLD = {
    Zone.LOCAL: 5000,
    Zone.REGIONAL: 8000,
}


def calculate_delivery(order: Order, zone: Zone) -> DeliveryOffer:
    """Рассчитать предложение по доставке заказа в заданной зоне."""
    pickup_refusal = _pickup_only_refusal(order.items)
    if pickup_refusal is not None:
        return pickup_refusal

    refusal = _weight_refusal(order.weight_kg)
    if refusal is not None:
        return refusal

    threshold = FREE_DELIVERY_THRESHOLD.get(zone)
    if threshold is not None and order.order_cost >= threshold:
        return DeliveryOffer(available=True, zone=zone, cost=0)

    return DeliveryOffer(
        available=True, zone=zone, cost=_delivery_cost(order.weight_kg, zone)
    )


def _pickup_only_refusal(items: tuple[OrderItem, ...]) -> DeliveryOffer | None:
    """Заказ с хотя бы одним товаром PICKUP_ONLY доставке не подлежит."""
    if any(item.pickup_only for item in items):
        return DeliveryOffer(available=False, reason=RefusalReason.PICKUP_ONLY_ITEM)
    return None


def _delivery_cost(weight_kg: float, zone: Zone) -> int:
    """Базовый тариф зоны плюс надбавка за килограммы сверх 5 кг."""
    return BASE_TARIFF[zone] + surcharge_kg(weight_kg) * SURCHARGE_PER_KG


def _weight_refusal(weight_kg: float) -> DeliveryOffer | None:
    """Валидация веса: строго больше 0 и не больше 30 кг."""
    if weight_kg <= 0:
        return DeliveryOffer(
            available=False, reason=RefusalReason.WEIGHT_MUST_BE_POSITIVE
        )
    if weight_kg > MAX_WEIGHT_KG:
        return DeliveryOffer(
            available=False, reason=RefusalReason.WEIGHT_EXCEEDS_MAX
        )
    return None


def surcharge_kg(weight_kg: float) -> int:
    """Количество килограммов сверх 5 кг (неполный кг считается как полный)."""
    extra = weight_kg - SURCHARGE_THRESHOLD_KG
    return math.ceil(extra) if extra > 0 else 0
