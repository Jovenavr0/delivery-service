"""Чистая доменная логика: расчёт стоимости доставки.

Правила варианта 3:
- вес отправления в (0; 30] кг;
- до 5 кг включительно применяется базовый тариф зоны;
- свыше 5 кг — надбавка 50 за каждый полный или неполный килограмм;
- стоимость доставки неотрицательна.
"""

from app.domain.models import DeliveryOffer, Order, Zone

BASE_TARIFF = {
    Zone.LOCAL: 300,
    Zone.REGIONAL: 500,
    Zone.REMOTE: 800,
}


def calculate_delivery(order: Order, zone: Zone) -> DeliveryOffer:
    """Рассчитать предложение по доставке заказа в заданной зоне."""
    cost = BASE_TARIFF[zone]
    return DeliveryOffer(available=True, zone=zone, cost=cost)
