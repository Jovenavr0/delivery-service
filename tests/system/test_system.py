"""Системные тесты собранной системы (S1–S7).

System-уровень: значимые сквозные сценарии целиком собранной системы —
настоящая логика сервиса и настоящий HTTP-обмен. Приложение и stub внешнего
Geo Service поднимаются как отдельные uvicorn-серверы, тест обращается к
приложению по сети, как реальный клиент.

Хранилища у сервиса нет (вариант 3 — расчёт без сохранения состояния),
поэтому «настоящее» здесь — логика + интеграция, а внешний Geo Service
заменён заглушкой, как и разрешает задание.

Нумерация соответствует финальной таблице отчёта (черновик ПР6):
S1 — успешный расчёт (8.5 кг / REGIONAL / 3300 → 700), S2 — бесплатная
доставка, S3 — отказ по весу, S4 — отказ из-за товара, S5 — нарушение
контракта stub-ом, S6 — Geo выключен, S7 — несуществующий адрес.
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

UNKNOWN_ADDRESS = "улица Пушкина, дом Колотушкина"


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
    def test_s1_successful_offer_end_to_end(self):
        """S1: сквозной расчёт — 8.5 кг, REGIONAL, заказ 3300 → стоимость 700."""
        stub = make_stub_app(zone="REGIONAL")
        address = "г. Тверь, ул. Новоторжская 3"
        payload = offer_payload(address=address, weight_kg=8.5, order_cost=3300)
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["order_id"] == "ord-sys"
        assert body["zone"] == "REGIONAL"
        assert body["weight_kg"] == 8.5
        assert body["cost"] == 700  # 500 + ceil(8.5 - 5) * 50
        # адрес дошёл до внешнего сервиса в неизменном виде
        assert stub.state.received == [address]

    def test_s2_free_delivery_local_end_to_end(self):
        """S2: сквозная бесплатная доставка — 11 кг, LOCAL, заказ 5100 → 0."""
        stub = make_stub_app(zone="LOCAL")
        payload = offer_payload(weight_kg=11.0, order_cost=5100)
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["order_id"] == "ord-sys"
        assert body["zone"] == "LOCAL"
        assert body["weight_kg"] == 11.0
        assert body["cost"] == 0

    def test_s3_overweight_refused_end_to_end(self):
        """S3: сквозной отказ по весу — 31 кг, REMOTE: причина, зона и вес в ответе."""
        stub = make_stub_app(zone="REMOTE")
        payload = offer_payload(weight_kg=31.0, order_cost=2500)
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "WEIGHT_EXCEEDS_MAX"
        assert body["zone"] == "REMOTE"
        assert body["weight_kg"] == 31.0
        assert body["cost"] is None

    def test_s4_pickup_only_refused_end_to_end(self):
        """S4: сквозной отказ из-за PICKUP_ONLY-товара — зона и вес в ответе."""
        stub = make_stub_app(zone="LOCAL")
        payload = offer_payload(
            weight_kg=4.0,
            order_cost=2500,
            items=[
                {"name": "книга", "pickup_only": False},
                {"name": "стол", "pickup_only": False},
                {"name": "диван", "pickup_only": True},
            ],
        )
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, payload)

        assert response.status_code == 200
        body = response.json()
        assert body["available"] is False
        assert body["reason"] == "PICKUP_ONLY_ITEM"
        assert body["zone"] == "LOCAL"
        assert body["weight_kg"] == 4.0
        assert body["cost"] is None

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
        """S6: Geo Service выключен (порт закрыт) → 503 с понятным сообщением."""
        app = create_app(geo_url="http://127.0.0.1:9")
        with ServerThread(app) as main_server:
            response = post_offer(main_server.base_url, offer_payload())

        assert response.status_code == 503
        assert "Сервис определения зоны недоступен" in response.json()["detail"]

    def test_s7_unknown_address_end_to_end(self):
        """S7: несуществующий адрес (Geo отвечает 404) → 422 о неверном адресе."""
        stub = make_stub_app(zone="LOCAL", unknown_addresses=(UNKNOWN_ADDRESS,))
        payload = offer_payload(address=UNKNOWN_ADDRESS)
        with ServerThread(stub) as geo_server:
            app = create_app(geo_url=geo_server.base_url)
            with ServerThread(app) as main_server:
                response = post_offer(main_server.base_url, payload)

        assert response.status_code == 422
        assert "адрес" in response.json()["detail"].lower()
