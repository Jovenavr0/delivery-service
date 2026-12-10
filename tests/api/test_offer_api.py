"""API-тесты публичной операции расчёта предложения по доставке (A1–A6).

API-уровень: реальное FastAPI-приложение (маршруты, pydantic-валидация,
доменная логика). Внешний Geo Service заменён фейком через app.state.geo —
нам важно поведение НАШЕЙ операции, а не работа внешнего компонента.
"""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.api

from app.domain.models import Zone
from app.geo.client import GeoServiceUnavailable
from app.main import create_app


class FakeGeo:
    """Фейковый Geo Service: возвращает заранее заданную зону или бросает ошибку."""

    def __init__(self, zone=Zone.LOCAL, error=None):
        self.zone = zone
        self.error = error

    async def classify(self, address: str) -> Zone:
        if self.error is not None:
            raise self.error
        return self.zone


def make_client(zone=Zone.LOCAL, error=None):
    app = create_app(geo_url="http://geo.test")
    app.state.geo = FakeGeo(zone=zone, error=error)
    return TestClient(app)


def offer_payload(**overrides):
    """Валидное тело запроса для POST /api/delivery/offer."""
    payload = {
        "order_id": "ord-1",
        "address": "г. Москва, ул. Ленина 1",
        "order_cost": 2000,
        "weight_kg": 4.0,
        "items": [{"name": "книга", "pickup_only": False}],
    }
    payload.update(overrides)
    return payload


class TestSuccessfulCalculation:
    def test_a1_successful_offer_local(self):
        """A1: мок Geo Service возвращает LOCAL → код 200 и верное тело ответа."""
        client = make_client(zone=Zone.LOCAL)
        response = client.post("/api/delivery/offer", json=offer_payload())

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["order_id"] == "ord-1"
        assert body["zone"] == "LOCAL"
        assert body["weight_kg"] == 4.0
        assert body["cost"] == 300

    def test_a3_free_delivery_regional(self):
        """A3: REGIONAL и стоимость заказа 8500 (порог 8000) → cost = 0."""
        client = make_client(zone=Zone.REGIONAL)
        response = client.post(
            "/api/delivery/offer", json=offer_payload(order_cost=8500, weight_kg=2.0)
        )

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["zone"] == "REGIONAL"
        assert body["cost"] == 0


class TestRefusals:
    def test_a2_pickup_only_item_refused(self):
        """A2: в заказе товар PICKUP_ONLY → отказ с причиной, стоимости нет."""
        client = make_client(zone=Zone.LOCAL)
        payload = offer_payload(items=[{"name": "диван", "pickup_only": True}])
        response = client.post("/api/delivery/offer", json=payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "PICKUP_ONLY_ITEM"
        assert body["message"]
        assert body["cost"] is None

    def test_a4_weight_over_limit_refused(self):
        """A4: вес 35 кг → отказ WEIGHT_EXCEEDS_MAX, стоимость не рассчитывается."""
        client = make_client(zone=Zone.REGIONAL)
        response = client.post("/api/delivery/offer", json=offer_payload(weight_kg=35.0))

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "WEIGHT_EXCEEDS_MAX"
        assert body["cost"] is None

    def test_a6_geo_service_unavailable_graceful(self):
        """A6: Geo Service недоступен → предсказуемая деградация, а не 500."""
        client = make_client(error=GeoServiceUnavailable("connection refused"))
        response = client.post("/api/delivery/offer", json=offer_payload())

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "GEO_SERVICE_UNAVAILABLE"
        assert body["message"]

    def test_a5_malformed_body_returns_422(self):
        """A5: нечисловой вес и пропавший адрес — 422, доменная логика не вызывается."""
        client = make_client()
        response = client.post(
            "/api/delivery/offer", json=offer_payload(weight_kg="abc", address=None)
        )

        assert response.status_code == 422
        body = response.json()
        assert body["detail"]
