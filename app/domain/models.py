"""Доменные модели сервиса доставки.

Типы описывают заказ, зону доставки и результат расчёта.
Домен не знает ничего про HTTP, FastAPI и внешний Geo Service.
"""

from dataclasses import dataclass
from enum import Enum


class Zone(str, Enum):
    """Зоны доставки, которые классифицирует внешний Geo Service."""

    LOCAL = "LOCAL"
    REGIONAL = "REGIONAL"
    REMOTE = "REMOTE"


class RefusalReason(str, Enum):
    """Машиночитаемые причины отказа в доставке."""

    PICKUP_ONLY_ITEM = "PICKUP_ONLY_ITEM"
    WEIGHT_MUST_BE_POSITIVE = "WEIGHT_MUST_BE_POSITIVE"
    WEIGHT_EXCEEDS_MAX = "WEIGHT_EXCEEDS_MAX"
    UNKNOWN_ZONE = "UNKNOWN_ZONE"
    GEO_SERVICE_UNAVAILABLE = "GEO_SERVICE_UNAVAILABLE"


@dataclass(frozen=True)
class OrderItem:
    """Позиция заказа. Признак pickup_only запрещает доставку всего заказа."""

    name: str
    pickup_only: bool = False


@dataclass(frozen=True)
class Order:
    """Заказ: то, что приложение знает о расчёте до обращения к Geo Service."""

    order_id: str
    order_cost: float
    weight_kg: float
    items: tuple[OrderItem, ...] = ()


@dataclass(frozen=True)
class DeliveryOffer:
    """Результат расчёта: предложение с ценой либо отказ с причиной."""

    available: bool
    zone: Zone | None = None
    cost: int | None = None
    reason: RefusalReason | None = None
