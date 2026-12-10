# delivery-service — ПР6, вариант 3

[![CI](https://github.com/Jovenavr0/delivery-service/actions/workflows/ci.yml/badge.svg)](https://github.com/Jovenavr0/delivery-service/actions)

Сервис считает стоимость доставки заказа. Зону определяет внешний Geo Service:
наш сервис отправляет ему адрес и получает обратно LOCAL / REGIONAL / REMOTE.

## Запуск

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Сам сервис (порт 8000):

```bash
uvicorn app.main:app --reload --port 8000
```

Заглушка Geo Service (порт 8001, зона задаётся через STUB_ZONE):

```bash
STUB_ZONE=LOCAL uvicorn stubs.geo_stub:app --port 8001
GEO_SERVICE_URL=http://localhost:8001 uvicorn app.main:app --port 8000
```

Проверить можно так:

```bash
curl -s -X POST http://localhost:8000/api/delivery/offer -H "Content-Type: application/json" -d '{"order_id":"ord-1","address":"г. Москва, ул. Ленина 1","order_cost":2000,"weight_kg":4.5,"items":[{"name":"книга","pickup_only":false}]}'
```

## Правила расчёта (вариант 3)

- вес: больше 0 и не больше 30 кг, ровно 30 можно;
- тарифы: LOCAL — 300, REGIONAL — 500, REMOTE — 800;
- до 5 кг включительно берётся базовый тариф, дальше +50 за каждый полный или
  неполный килограмм;
- заказ на сумму от 5000 (LOCAL) или от 8000 (REGIONAL) — доставка бесплатная;
  для REMOTE бесплатной не бывает;
- если в заказе есть товар с PICKUP_ONLY — в доставке отказываем целиком;
- когда доставить нельзя, возвращаем причину отказа.

## Что возвращает API

| Ситуация | Код | Тело |
|---|---|---|
| доставить можно | 200 | available=true, order_id, zone, weight_kg, cost |
| отказ по весу или PICKUP_ONLY | 200 | available=false, order_id, zone, weight_kg, reason, message |
| Geo вернул неизвестную зону | 200 | available=false, reason=UNKNOWN_ZONE |
| тело запроса не по схеме | 422 | ошибки pydantic |
| адрес не найден (Geo вернул 404) | 422 | detail |
| Geo Service недоступен | 503 | detail |

## Тесты

```bash
pytest
pytest -m unit      # калькулятор, без HTTP
pytest -m api       # эндпоинт, Geo подменён фейком
pytest -m contract  # запросы к Geo Service через httpx.MockTransport
pytest -m system    # два реальных процесса uvicorn: сервис + заглушка Geo
```

Что на каждом уровне реальное, а что подменено:

| Уровень | Реальное | Подмена |
|---|---|---|
| unit | калькулятор и все правила расчёта | зона передаётся аргументом, HTTP нет |
| api | FastAPI: маршрут, pydantic, домен | Geo — FakeGeo через app.state.geo |
| contract | GeoServiceClient: формат запроса, разбор ответа | транспорт — httpx.MockTransport |
| system | сервис целиком, настоящий HTTP между процессами | Geo Service — stubs/geo_stub.py |

БД в сервисе нет: по варианту состояние хранить не нужно, поэтому
system-тесты проверяют логику и связку с Geo, а не сохранение данных.

## Сценарии и тесты

| ID | Тест | Что проверяет |
|---|---|---|
| U1 | `unit/test_calculator.py::test_u1_valid_weight_boundaries_calculated` | LOCAL, 4/5/30 кг — расчёт стоимости (30 кг → 1550) |
| U2 | `TestBaseTariff::test_u2_base_tariff_depends_on_zone` | 300 / 500 / 800 по зонам |
| U3 | `TestWeightLimits::test_u3_*` | вес -1/0/30.01/31 — отказ с причиной |
| U4 | `TestFreeDelivery::test_u4_*` | пороги 5000/8000 включительно, REMOTE не бесплатный |
| U5 | `TestWeightSurcharge::test_u5_*` | надбавка 50/кг свыше 5, границы 5.0/5.1/6.2/8 |
| U6 | `TestPickupOnly::test_u6_*` | отказ PICKUP_ONLY, стоимость >= 0 |
| A1 | `api/test_offer_api.py::test_a1_successful_offer_local` | 200 и верное тело |
| A2 | `test_a2_pickup_only_item_refused` | отказ с причиной, зоной и весом |
| A3 | `test_a3_invalid_schema_returns_422` | 422 без обязательного поля address |
| A4 | `test_a4_geo_service_unavailable_returns_503` | 503 при недоступности Geo |
| A5 | `test_a5_unknown_address_returns_422` | 422 на несуществующий адрес |
| A6 | `test_a6_free_delivery_regional` | cost = 0 на пороге |
| A7 | `test_a7_weight_over_limit_refused` | отказ по весу |
| C1 | `contract/test_geo_client_contract.py::test_c1_request_format` | POST /classify, `{"address": ...}` |
| C2 | `test_c2_valid_zone_is_parsed_to_domain_enum` | зона парсится в enum |
| C3 | `test_c3_unknown_zone_is_contract_violation` | неизвестная зона — нарушение контракта |
| C4 | `test_c4_missing_zone_field_is_contract_violation` | ответ без zone — нарушение |
| C5 | `test_c5_unknown_address_raises_address_not_found` | 404 от Geo → GeoAddressNotFound |
| C6 | `TestFailureContract::test_c6_*` | HTTP 500 / обрыв связи → GeoServiceUnavailable |
| S1 | `system/test_system.py::test_s1_successful_offer_end_to_end` | 8.5 кг / REGIONAL / 3300 → 700 |
| S2 | `test_s2_free_delivery_local_end_to_end` | 11 кг / LOCAL / 5100 → 0 |
| S3 | `test_s3_overweight_refused_end_to_end` | 31 кг → отказ с зоной и весом |
| S4 | `test_s4_pickup_only_refused_end_to_end` | отказ PICKUP_ONLY с зоной и весом |
| S5 | `test_s5_stub_returns_invalid_zone` | нарушение контракта не роняет систему |
| S6 | `test_s6_geo_service_down` | Geo выключен → 503 |
| S7 | `test_s7_unknown_address_end_to_end` | несуществующий адрес → 422 |

## TDD

Писали по циклу Red → Green → Refactor: сначала падающий тест
(`test: ... [Red]`), потом код, чтобы тест прошёл (`feat: ... [Green]`),
потом чистка (`refactor: ...`). Вся история: `git log --oneline --graph --all`.

Работа шла в двух ветках, влиты через PR:

1. `feat/delivery-calculator` — тарифы по зонам, надбавка за вес, границы веса.
2. `feat/free-delivery-api` — бесплатная доставка, PICKUP_ONLY, API,
   контрактные и системные тесты.

## Участники и вклад

| Кто | Что делал |
| --- | --- |
| Карпенко Вадим (Jovenavr0) | скелет проекта, валидация веса, рефакторинг калькулятора, контрактный уровень Geo, README, слияние PR |
| Квачук Сергей (dev1lfreak) | unit-сценарии тарифов и веса (U1–U5), CI в GitHub Actions, бейдж, скрипты запуска, шаблоны issue |
| Карамышева Полина (krmplov) | бесплатная доставка и PICKUP_ONLY (U4, U6), выравнивание сценариев, параметризованные тесты границ |
| Ким Валерия (kimvlry) | API-уровень (A1–A6), системные тесты (S1–S6), README, CHANGELOG, CONTRIBUTING |
