"""Маршруты публичного API.

Единственная публичная операция — расчёт предложения по доставке:
POST /api/delivery/offer.
"""

from fastapi import APIRouter, Request

from app.api.schemas import OfferRequest, OfferResponse
from app.domain.calculator import calculate_delivery
from app.domain.models import Order, OrderItem, RefusalReason
from app.geo.client import GeoContractViolation, GeoServiceUnavailable

REASON_MESSAGES = {
    RefusalReason.PICKUP_ONLY_ITEM: (
        "В заказе есть товары с самовывозом (PICKUP_ONLY) — доставка недоступна"
    ),
    RefusalReason.WEIGHT_MUST_BE_POSITIVE: (
        "Вес отправления должен быть больше нуля"
    ),
    RefusalReason.WEIGHT_EXCEEDS_MAX: (
        "Вес отправления не может превышать 30 кг"
    ),
    RefusalReason.UNKNOWN_ZONE: (
        "Geo Service вернул неизвестную зону доставки"
    ),
    RefusalReason.GEO_SERVICE_UNAVAILABLE: (
        "Сервис определения зоны недоступен, попробуйте позже"
    ),
}


def build_router() -> APIRouter:
    router = APIRouter()

    @router.post("/api/delivery/offer", response_model=OfferResponse)
    async def create_offer(req: OfferRequest, request: Request) -> OfferResponse:
        geo = request.app.state.geo
        order = Order(
            order_id=req.order_id,
            order_cost=req.order_cost,
            weight_kg=req.weight_kg,
            items=tuple(
                OrderItem(name=item.name, pickup_only=item.pickup_only)
                for item in req.items
            ),
        )

        try:
            zone = await geo.classify(req.address)
        except GeoContractViolation:
            # Контракт Geo Service нарушен: не роняем запрос, отдаём понятную причину.
            return _refusal_response(req.order_id, RefusalReason.UNKNOWN_ZONE)
        except GeoServiceUnavailable:
            return _refusal_response(req.order_id, RefusalReason.GEO_SERVICE_UNAVAILABLE)

        result = calculate_delivery(order, zone)

        if result.available:
            return OfferResponse(
                order_id=req.order_id,
                available=True,
                zone=result.zone.value,
                weight_kg=req.weight_kg,
                cost=result.cost,
            )
        return _refusal_response(req.order_id, result.reason)

    return router


def _refusal_response(order_id: str, reason: RefusalReason) -> OfferResponse:
    """Отказ: машиночитаемая причина плюс человекочитаемое сообщение."""
    return OfferResponse(
        order_id=order_id,
        available=False,
        reason=reason.value,
        message=REASON_MESSAGES.get(reason, "Доставка недоступна"),
    )
