"""Конфигурация приложения.

Адрес внешнего Geo Service задаётся переменной окружения GEO_SERVICE_URL.
Определение зоны доставки не входит в ответственность сервиса — мы только
передаём адрес и получаем классификацию зоны.
"""

import os

DEFAULT_GEO_SERVICE_URL = "http://localhost:8001"


def get_geo_service_url() -> str:
    """URL внешнего Geo Service."""
    return os.environ.get("GEO_SERVICE_URL", DEFAULT_GEO_SERVICE_URL)
