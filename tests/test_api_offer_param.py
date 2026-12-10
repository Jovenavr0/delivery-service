"""Параметризованные API-проверки: тарифы по зонам, отказы, бесплатная доставка.

API-уровень: реальное FastAPI-приложение, внешний Geo Service заменён фейком
через app.state.geo (тот же приём, что и в основном наборе API-сценариев).
Проверяется HTTP-контракт POST /api/delivery/offer: код 200 и структура тела
offer'а или отказа — таблично, через @pytest.mark.parametrize.
"""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.api

from app.domain.models import Zone
from app.main import create_app


class FakeGeo:
    """Фейковый Geo Service: возвращает заданную зону."""

    def __init__(self, zone: Zone):
        self.zone = zone

    async def classify(self, address: str) -> Zone:
        return self.zone


def make_client(zone: Zone) -> TestClient:
    app = create_app(geo_url="http://geo.test")
    app.state.geo = FakeGeo(zone=zone)
    return TestClient(app)


def offer_payload(**overrides):
    """Валидное тело запроса для POST /api/delivery/offer."""
    payload = {
        "order_id": "ord-param",
        "address": "г. Москва, ул. Ленина 1",
        "order_cost": 2000,
        "weight_kg": 3.0,
        "items": [{"name": "книга", "pickup_only": False}],
    }
    payload.update(overrides)
    return payload


class TestApiZoneTariffs:
    """Тарифы 300 / 500 / 800 доходят до тела HTTP-ответа без изменений."""

    @pytest.mark.parametrize(
        ("zone", "expected_cost"),
        [
            pytest.param(Zone.LOCAL, 300, id="LOCAL"),
            pytest.param(Zone.REGIONAL, 500, id="REGIONAL"),
            pytest.param(Zone.REMOTE, 800, id="REMOTE"),
        ],
    )
    def test_tariff_reaches_http_response(self, zone: Zone, expected_cost: int):
        response = make_client(zone).post("/api/delivery/offer", json=offer_payload())
        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["zone"] == zone.value
        assert body["cost"] == expected_cost
        assert body["reason"] is None


class TestApiPickupOnlyRefusal:
    """Отказ PICKUP_ONLY_ITEM через API: код 200, доступно=false, причина в теле."""

    @pytest.mark.parametrize(
        "zone",
        [
            pytest.param(Zone.LOCAL, id="LOCAL"),
            pytest.param(Zone.REGIONAL, id="REGIONAL"),
            pytest.param(Zone.REMOTE, id="REMOTE"),
        ],
    )
    def test_pickup_only_refused_with_200(self, zone: Zone):
        payload = offer_payload(items=[{"name": "диван", "pickup_only": True}])
        response = make_client(zone).post("/api/delivery/offer", json=payload)
        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "PICKUP_ONLY_ITEM"
        assert body["cost"] is None


class TestApiFreeDelivery:
    """Пороги бесплатной доставки видны в HTTP-ответе."""

    @pytest.mark.parametrize(
        ("zone", "order_cost", "expected_cost"),
        [
            pytest.param(Zone.LOCAL, 5000, 0, id="LOCAL от 5000 — бесплатно"),
            pytest.param(Zone.REGIONAL, 8000, 0, id="REGIONAL от 8000 — бесплатно"),
            pytest.param(Zone.REMOTE, 10000, 800, id="REMOTE — бесплатно не бывает"),
        ],
    )
    def test_free_delivery_thresholds(
        self, zone: Zone, order_cost: float, expected_cost: int
    ):
        payload = offer_payload(order_cost=order_cost, weight_kg=2.0)
        response = make_client(zone).post("/api/delivery/offer", json=payload)
        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["cost"] == expected_cost
