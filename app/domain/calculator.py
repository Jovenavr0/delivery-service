"""Чистая доменная логика: расчёт стоимости доставки.

Правила варианта 3:
- вес отправления в (0; 30] кг;
- до 5 кг включительно применяется базовый тариф зоны;
- свыше 5 кг — надбавка 50 за каждый полный или неполный килограмм;
- стоимость доставки неотрицательна.
"""

import math

from app.domain.models import DeliveryOffer, Order, RefusalReason, Zone

BASE_TARIFF = {
    Zone.LOCAL: 300,
    Zone.REGIONAL: 500,
    Zone.REMOTE: 800,
}

SURCHARGE_THRESHOLD_KG = 5.0
SURCHARGE_PER_KG = 50
MAX_WEIGHT_KG = 30.0


def calculate_delivery(order: Order, zone: Zone) -> DeliveryOffer:
    """Рассчитать предложение по доставке заказа в заданной зоне."""
    weight_refusal = _weight_refusal(order.weight_kg)
    if weight_refusal is not None:
        return weight_refusal

    cost = BASE_TARIFF[zone]
    cost += surcharge_kg(order.weight_kg) * SURCHARGE_PER_KG
    return DeliveryOffer(available=True, zone=zone, cost=cost)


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
