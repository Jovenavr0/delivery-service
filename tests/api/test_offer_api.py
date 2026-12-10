"""API-тесты публичной операции расчёта предложения по доставке (A1–A7).

API-уровень: реальное FastAPI-приложение (маршруты, pydantic-валидация,
доменная логика). Внешний Geo Service заменён фейком через app.state.geo —
нам важно поведение НАШЕЙ операции, а не работа внешнего компонента.

Нумерация соответствует финальной таблице отчёта (черновик ПР6):
A1 — успешный расчёт, A2 — отказ из-за товара, A3 — неверная схема,
A4 — недоступность Geo (503), A5 — неверный адрес (422),
A6 — бесплатная доставка, A7 — отказ по весу.
"""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.api

from app.domain.models import Zone
from app.geo.client import GeoAddressNotFound, GeoServiceUnavailable
from app.main import create_app

UNKNOWN_ADDRESS_MARKER = "Колотушкина"


class FakeGeo:
    """Фейковый Geo Service: заданная зона, ошибка или «неизвестный» адрес."""

    def __init__(self, zone=Zone.LOCAL, error=None):
        self.zone = zone
        self.error = error

    async def classify(self, address: str) -> Zone:
        if UNKNOWN_ADDRESS_MARKER in address:
            raise GeoAddressNotFound(f"Адрес не найден: {address}")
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

    def test_a6_free_delivery_regional(self):
        """A6: REGIONAL и стоимость заказа 8500 (порог 8000) → cost = 0."""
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
        """A2: в заказе товар PICKUP_ONLY → отказ: причина, зона и вес известны."""
        client = make_client(zone=Zone.LOCAL)
        payload = offer_payload(items=[{"name": "диван", "pickup_only": True}])
        response = client.post("/api/delivery/offer", json=payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "PICKUP_ONLY_ITEM"
        assert body["message"]
        assert body["zone"] == "LOCAL"
        assert body["weight_kg"] == 4.0
        assert body["cost"] is None

    def test_a7_weight_over_limit_refused(self):
        """A7: вес 35 кг → отказ WEIGHT_EXCEEDS_MAX с зоной и весом в теле."""
        client = make_client(zone=Zone.REGIONAL)
        response = client.post("/api/delivery/offer", json=offer_payload(weight_kg=35.0))

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "WEIGHT_EXCEEDS_MAX"
        assert body["zone"] == "REGIONAL"
        assert body["weight_kg"] == 35.0
        assert body["cost"] is None


class TestApiErrors:
    def test_a3_invalid_schema_returns_422(self):
        """A3: тело без обязательного поля address (и нечисловой вес) → 422 с описанием."""
        client = make_client()

        without_address = offer_payload()
        del without_address["address"]
        response = client.post("/api/delivery/offer", json=without_address)

        assert response.status_code == 422
        detail = str(response.json()["detail"])
        assert "address" in detail.lower()

        bad_weight = client.post(
            "/api/delivery/offer", json=offer_payload(weight_kg="abc")
        )
        assert bad_weight.status_code == 422

    def test_a4_geo_service_unavailable_returns_503(self):
        """A4: Geo Service недоступен (таймаут/сбой) → 503 и понятное сообщение."""
        client = make_client(error=GeoServiceUnavailable("connection timed out"))
        response = client.post("/api/delivery/offer", json=offer_payload())

        assert response.status_code == 503
        assert "Сервис определения зоны недоступен" in response.json()["detail"]

    def test_a5_unknown_address_returns_422(self):
        """A5: несуществующий адрес (Geo отвечает 404) → 422 о неверном адресе."""
        client = make_client(zone=Zone.LOCAL)
        payload = offer_payload(address=f"улица Пушкина, дом {UNKNOWN_ADDRESS_MARKER}")
        response = client.post("/api/delivery/offer", json=payload)

        assert response.status_code == 422
        assert "адрес" in response.json()["detail"].lower()
