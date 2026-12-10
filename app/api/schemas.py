"""Схемы запросов и ответов публичного API (pydantic).

Проверка диапазонов веса — ответственность доменной логики: так refusal
возвращается как бизнес-результат с понятной причиной. Здесь проверяется
только структура запроса.
"""

from pydantic import BaseModel, Field


class ItemIn(BaseModel):
    """Позиция заказа в запросе."""

    name: str
    pickup_only: bool = False


class OfferRequest(BaseModel):
    """Запрос на расчёт предложения по доставке."""

    order_id: str
    address: str
    order_cost: float = Field(ge=0)
    weight_kg: float
    items: list[ItemIn] = Field(default_factory=list)


class OfferResponse(BaseModel):
    """Предложение по доставке либо отказ с понятной причиной."""

    order_id: str
    available: bool
    zone: str | None = None
    weight_kg: float | None = None
    cost: int | None = None
    reason: str | None = None
    message: str | None = None
