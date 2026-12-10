"""Точка входа приложения.

Запуск: uvicorn app.main:app --port 8000
"""

from fastapi import FastAPI

from app.api.routes import build_router
from app.config import get_geo_service_url
from app.geo.client import GeoServiceClient


def create_app(geo_url: str | None = None) -> FastAPI:
    """Фабрика приложения. geo_url позволяет подставить адрес stub Geo Service."""
    app = FastAPI(title="Delivery Cost Service", version="1.0.0")
    app.state.geo = GeoServiceClient(geo_url or get_geo_service_url())
    app.include_router(build_router())
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
