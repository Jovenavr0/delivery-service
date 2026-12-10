"""Stub внешнего Geo Service: для системных тестов и локальной разработки.

Запуск отдельным процессом:
    STUB_ZONE=REGIONAL uvicorn stubs.geo_stub:app --port 8001

Переменные окружения:
    STUB_ZONE — зона в ответе (LOCAL / REGIONAL / REMOTE), по умолчанию LOCAL;
    STUB_MODE — normal | invalid | error (некорректная зона / HTTP 500).

Для системных тестов используйте make_stub_app(zone=..., mode=...) —
тогда параметры задаются явно, а список полученных адресов доступен
в app.state.received. Адреса из unknown_addresses stub «не знает»
и отвечает на них HTTP 404 — так моделируется несуществующий адрес.
"""

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


def make_stub_app(
    zone: str | None = None,
    mode: str | None = None,
    unknown_addresses: tuple[str, ...] = (),
) -> FastAPI:
    """Собрать stub Geo Service с заданным поведением."""
    zone = zone or os.environ.get("STUB_ZONE", "LOCAL")
    mode = mode or os.environ.get("STUB_MODE", "normal")
    received: list[str] = []

    app = FastAPI(title="Geo Service Stub")
    app.state.received = received

    @app.post("/classify")
    async def classify(request: Request):
        try:
            body = await request.json()
        except Exception:
            body = {}
        address = str(body.get("address", ""))
        received.append(address)

        if mode == "error":
            return JSONResponse(
                status_code=500, content={"detail": "stub настроен на ошибку"}
            )
        if mode == "invalid":
            return {"zone": "MOON"}
        if not address.strip():
            return JSONResponse(
                status_code=400, content={"detail": "address обязателен"}
            )
        if any(unknown in address for unknown in unknown_addresses):
            return JSONResponse(
                status_code=404,
                content={"detail": "address not found"},
            )
        return {"zone": zone}

    return app


app = make_stub_app()
