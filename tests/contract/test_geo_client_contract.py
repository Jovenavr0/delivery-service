"""Контрактные тесты взаимодействия с Geo Service (C1–C6).

Контрактный уровень: фиксируем СУЩЕСТВЕННЫЕ ожидания нашего приложения
относительно внешнего Geo Service — что мы отправляем и что ожидаем получить.
Реального сервера нет: HTTP-транспорт httpx подменяется MockTransport,
но клиент (формат запроса, разбор ответа, обработка ошибок) — настоящий.

Нумерация соответствует финальной таблице отчёта (черновик ПР6):
C1 — формат запроса, C2 — разбор корректного ответа, C3 — неизвестная зона,
C4 — ответ без поля zone, C5 — неизвестный адрес (404),
C6 — недоступность Geo Service (HTTP 500 / обрыв соединения).
"""

import asyncio
import json

import httpx
import pytest

pytestmark = pytest.mark.contract

from app.domain.models import Zone
from app.geo.client import (
    GeoAddressNotFound,
    GeoContractViolation,
    GeoServiceClient,
    GeoServiceUnavailable,
)

GEO_URL = "http://geo-service.test"


def run(coro):
    return asyncio.run(coro)


class RecordingTransport(httpx.AsyncBaseTransport):
    """Транспорт-двойник: запоминает запрос и отдаёт заданный ответ."""

    def __init__(self, response=None, handler=None):
        self.requests = []
        self._response = response
        self._handler = handler

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self._handler is not None:
            return self._handler(request)
        return self._response


def json_response(payload, status_code=200):
    return httpx.Response(
        status_code=status_code,
        json=payload,
        headers={"content-type": "application/json"},
    )


class TestRequestContract:
    def test_c1_request_format(self):
        """C1: клиент шлёт POST /classify c JSON {"address": ...} и application/json."""
        transport = RecordingTransport(response=json_response({"zone": "LOCAL"}))
        client = GeoServiceClient(GEO_URL, transport=transport)

        run(client.classify("г. Москва, ул. Ленина 1"))

        assert len(transport.requests) == 1
        request = transport.requests[0]
        assert request.method == "POST"
        assert request.url.path == "/classify"
        assert request.headers["content-type"] == "application/json"
        assert json.loads(request.content) == {"address": "г. Москва, ул. Ленина 1"}


class TestResponseContract:
    def test_c2_valid_zone_is_parsed_to_domain_enum(self):
        """C2: {"zone": "REGIONAL"} → Zone.REGIONAL (приведение к доменному перечислению)."""
        transport = RecordingTransport(response=json_response({"zone": "REGIONAL"}))
        client = GeoServiceClient(GEO_URL, transport=transport)

        zone = run(client.classify("г. Тверь, ул. Новоторжская 3"))

        assert zone == Zone.REGIONAL

    def test_c3_unknown_zone_is_contract_violation(self):
        """C3: зона вне {LOCAL, REGIONAL, REMOTE} — нарушение контракта."""
        transport = RecordingTransport(response=json_response({"zone": "MOON"}))
        client = GeoServiceClient(GEO_URL, transport=transport)

        with pytest.raises(GeoContractViolation):
            run(client.classify("адрес"))

    def test_c4_missing_zone_field_is_contract_violation(self):
        """C4: ответ без обязательного поля zone — нарушение контракта."""
        transport = RecordingTransport(response=json_response({"ok": True}))
        client = GeoServiceClient(GEO_URL, transport=transport)

        with pytest.raises(GeoContractViolation):
            run(client.classify("адрес"))


class TestFailureContract:
    def test_c5_unknown_address_raises_address_not_found(self):
        """C5: Geo отвечает 404 на адрес → GeoAddressNotFound (ошибка данных, не авария)."""
        transport = RecordingTransport(
            response=json_response({"detail": "address not found"}, status_code=404)
        )
        client = GeoServiceClient(GEO_URL, transport=transport)

        with pytest.raises(GeoAddressNotFound):
            run(client.classify("улица Пушкина, дом Колотушкина"))

    def test_c6_http_error_is_unavailable(self):
        """C6: HTTP 500 от Geo Service — GeoServiceUnavailable, а не сырое исключение."""
        transport = RecordingTransport(
            response=json_response({"detail": "boom"}, status_code=500)
        )
        client = GeoServiceClient(GEO_URL, transport=transport)

        with pytest.raises(GeoServiceUnavailable):
            run(client.classify("адрес"))

    def test_c6_connection_error_is_unavailable(self):
        """C6: невозможность установить соединение — тоже GeoServiceUnavailable."""
        def handler(request):
            raise httpx.ConnectError("connection refused")

        transport = RecordingTransport(handler=handler)
        client = GeoServiceClient(GEO_URL, transport=transport)

        with pytest.raises(GeoServiceUnavailable):
            run(client.classify("адрес"))
