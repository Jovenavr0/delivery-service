"""Чистая доменная логика: расчёт стоимости доставки.

Правила варианта 3:
- вес отправления в (0; 30] кг;
- до 5 кг включительно применяется базовый тариф зоны;
- свыше 5 кг — надбавка 50 за каждый полный или неполный килограмм;
- стоимость доставки неотрицательна.
"""

import math

from app.domain.models import DeliveryOffer, Order, Zone

BASE_TARIFF = {
    Zone.LOCAL: 300,
    Zone.REGIONAL: 500,
    Zone.REMOTE: 800,
}

SURCHARGE_THRESHOLD_KG = 5.0
SURCHARGE_PER_KG = 50


def calculate_delivery(order: Order, zone: Zone) -> DeliveryOffer:
    """Рассчитать предложение по доставке заказа в заданной зоне."""
    cost = BASE_TARIFF[zone]
    cost += surcharge_kg(order.weight_kg) * SURCHARGE_PER_KG
    return DeliveryOffer(available=True, zone=zone, cost=cost)


def surcharge_kg(weight_kg: float) -> int:
    """Количество килограммов сверх 5 кг (неполный кг считается как полный)."""
    extra = weight_kg - SURCHARGE_THRESHOLD_KG
    return math.ceil(extra) if extra > 0 else 0
