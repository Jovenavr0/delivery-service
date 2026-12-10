"""Системные тесты собранной системы (S1–S6).

System-уровень: значимые сквозные сценарии целиком собранной системы —
настоящая логика сервиса и настоящий HTTP-обмен. Приложение и stub внешнего
Geo Service поднимаются как отдельные uvicorn-серверы, тест обращается к
приложению по сети, как реальный клиент.

Хранилища у сервиса нет (вариант 3 — расчёт без сохранения состояния),
поэтому «настоящее» здесь — логика + интеграция, а внешний Geo Service
заменён заглушкой, как и разрешает задание.
"""

import httpx
import pytest
import threading
import time
import socket
import uvicorn

pytestmark = pytest.mark.system

from app.main import create_app
from stubs.geo_stub import make_stub_app


def free_port() -> int:
    """Свободный TCP-порт на localhost."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class ServerThread:
    """Настоящий uvicorn-сервер в фоновом потоке с ожиданием старта."""

    def __init__(self, app):
        self.app = app
        self.port = free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        config = uvicorn.Config(
            app, host="127.0.0.1", port=self.port, log_level="error"
        )
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        deadline = time.time() + 15
        while not self.server.started and time.time() < deadline:
            time.sleep(0.02)
        if not self.server.started:
            raise RuntimeError("Сервер не стартовал за 15 секунд")
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(timeout=10)
        return False


def offer_payload(**overrides):
    payload = {
        "order_id": "ord-sys",
        "address": "г. Москва, ул. Ленина 1, кв. 5",
        "order_cost": 2000,
        "weight_kg": 4.0,
        "items": [{"name": "книга", "pickup_only": False}],
    }
    payload.update(overrides)
    return payload


def post_offer(main_base_url: str, payload) -> httpx.Response:
    with httpx.Client(timeout=15) as http:
        return http.post(main_base_url + "/api/delivery/offer", json=payload)


class TestEndToEnd:
    def test_s1_happy_path(self):
        """S1: сквозной успех — запрос клиента до ответа с рассчитанной стоимостью."""
        stub = make_stub_app(zone="LOCAL")
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, offer_payload())

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["order_id"] == "ord-sys"
        assert body["zone"] == "LOCAL"
        assert body["weight_kg"] == 4.0
        assert body["cost"] == 300
        # адрес дошёл до внешнего сервиса в неизменном виде
        assert stub.state.received == ["г. Москва, ул. Ленина 1, кв. 5"]

    def test_s2_pickup_only_end_to_end(self):
        """S2: сквозной отказ из-за PICKUP_ONLY-товара в собранной системе."""
        stub = make_stub_app(zone="LOCAL")
        payload = offer_payload(items=[{"name": "диван", "pickup_only": True}])
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "PICKUP_ONLY_ITEM"
        assert body["cost"] is None

    def test_s3_free_delivery_regional_end_to_end(self):
        """S3: сквозная бесплатная доставка REGIONAL при заказе от 8000."""
        stub = make_stub_app(zone="REGIONAL")
        payload = offer_payload(order_cost=9000, weight_kg=2.0)
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["zone"] == "REGIONAL"
        assert body["cost"] == 0

    def test_s4_overweight_end_to_end(self):
        """S4: сквозной отказ по весу (35 кг) в собранной системе."""
        stub = make_stub_app(zone="REGIONAL")
        payload = offer_payload(weight_kg=35.0)
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "WEIGHT_EXCEEDS_MAX"

    def test_s5_stub_returns_invalid_zone(self):
        """S5: stub нарушает контракт (zone=MOON) — система не падает, отдаёт причину."""
        stub = make_stub_app(mode="invalid")
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, offer_payload())

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "UNKNOWN_ZONE"

    def test_s6_geo_service_down(self):
        """S6: Geo Service выключен (порт закрыт) — понятная деградация, не 500."""
        app = create_app(geo_url="http://127.0.0.1:9")
        with ServerThread(app) as main_server:
            response = post_offer(main_server.base_url, offer_payload())

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "GEO_SERVICE_UNAVAILABLE"
