"""Клиент внешнего Geo Service.

Контракт взаимодействия (зафиксирован контрактными тестами):
- запрос: POST {base_url}/classify с JSON {"address": "<адрес доставки>"};
- успешный ответ: 200 с JSON {"zone": "LOCAL" | "REGIONAL" | "REMOTE"};
- ответ без поля zone или с неизвестной зоной — нарушение контракта;
- 404/400 на адрес — адрес не найден (наша ошибка данных, не авария сервиса);
- недоступность сервиса и прочие ошибки HTTP не должны ронять приложение.

Параметр transport позволяет подменить HTTP-транспорт в контрактных тестах
(httpx.MockTransport) без изменения самого клиента.
"""

import httpx

from app.domain.models import Zone


class GeoServiceError(Exception):
    """Базовая ошибка взаимодействия с Geo Service."""


class GeoServiceUnavailable(GeoServiceError):
    """Geo Service недоступен или вернул ошибку HTTP."""


class GeoAddressNotFound(GeoServiceError):
    """Geo Service не знает переданный адрес (HTTP 404/400)."""


class GeoContractViolation(GeoServiceError):
    """Ответ Geo Service нарушает контракт (нет поля zone, неизвестная зона)."""


class GeoServiceClient:
    """HTTP-клиент классификатора зоны доставки."""

    def __init__(
        self,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 5.0,
    ):
        self._base_url = base_url.rstrip("/")
        self._transport = transport
        self._timeout = timeout

    async def classify(self, address: str) -> Zone:
        """Передать адрес и получить классификацию зоны.

        Отправляет ровно {"address": ...} — больше Geo Service не требуется.
        """
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                transport=self._transport,
                timeout=self._timeout,
            ) as client:
                response = await client.post("/classify", json={"address": address})
        except httpx.HTTPError as exc:
            raise GeoServiceUnavailable(f"Geo Service недоступен: {exc}") from exc

        if response.status_code in (400, 404):
            raise GeoAddressNotFound(
                f"Geo Service не смог классифицировать адрес "
                f"(HTTP {response.status_code})"
            )
        if response.status_code != 200:
            raise GeoServiceUnavailable(
                f"Geo Service вернул статус {response.status_code}"
            )
        return self._parse_zone(response)

    def _parse_zone(self, response: httpx.Response) -> Zone:
        """Строгий разбор ответа по контракту."""
        try:
            payload = response.json()
        except ValueError as exc:
            raise GeoContractViolation("Geo Service вернул не-JSON ответ") from exc

        if not isinstance(payload, dict) or "zone" not in payload:
            raise GeoContractViolation("В ответе Geo Service нет поля zone")

        raw_zone = payload["zone"]
        try:
            return Zone(raw_zone)
        except ValueError as exc:
            raise GeoContractViolation(
                f"Неизвестная зона доставки: {raw_zone!r}"
            ) from exc
