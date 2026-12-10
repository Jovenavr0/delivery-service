# Delivery Cost Service — Практическая работа 6, вариант 3

Сервис определяет возможность доставки заказа и рассчитывает её стоимость.
Зону доставки определяет **внешний Geo Service**: наш сервис передаёт ему адрес
и получает классификацию `LOCAL` / `REGIONAL` / `REMOTE`.

## Установка и запуск

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Сервис (порт 8000):

```bash
uvicorn app.main:app --reload --port 8000
```

Stub внешнего Geo Service (порт 8001, зона задаётся переменной `STUB_ZONE`):

```bash
STUB_ZONE=LOCAL uvicorn stubs.geo_stub:app --port 8001
GEO_SERVICE_URL=http://localhost:8001 uvicorn app.main:app --port 8000
```

Пример запроса:

```bash
curl -s -X POST http://localhost:8000/api/delivery/offer \
  -H "Content-Type: application/json" \
  -d '{"order_id":"ord-1","address":"г. Москва, ул. Ленина 1","order_cost":2000,"weight_kg":4.5,"items":[{"name":"книга","pickup_only":false}]}'
```

## Правила расчёта (вариант 3)

- вес отправления строго больше 0 и не больше 30 кг (30 кг допустимо);
- базовый тариф: LOCAL — 300, REGIONAL — 500, REMOTE — 800;
- до 5 кг включительно — базовый тариф; свыше — +50 за каждый полный/неполный кг;
- бесплатная доставка при стоимости **заказа** от 5000 (LOCAL) и от 8000
  (REGIONAL) включительно; REMOTE — всегда платная;
- товар с признаком PICKUP_ONLY делает доставку заказа невозможной;
- при невозможности доставки возвращается понятная причина отказа.

## Четыре вида тестов

```bash
pytest                 # все виды
pytest -m unit         # доменная логика в изоляции
pytest -m api          # публичный эндпоинт (FastAPI + фейковый Geo)
pytest -m contract     # контракт с Geo Service (httpx.MockTransport)
pytest -m system       # собранная система: два настоящих HTTP-сервера
```

### Границы тестов: что настоящее, что заменено

| Вид | Настоящее | Заменено |
|---|---|---|
| Unit | `DeliveryCalculator` — все правила расчёта | нет внешних зависимостей: зона передаётся напрямую |
| API | FastAPI-приложение: маршрут, pydantic, домен | Geo Service → `FakeGeo` через `app.state.geo` |
| Contract | `GeoServiceClient`: формат запроса и разбор ответа | HTTP-транспорт → `httpx.MockTransport` |
| System | весь сервис + реальный HTTP-обмен между процессами | внешний Geo Service → `stubs/geo_stub.py` (uvicorn) |

Хранилища у сервиса нет — вариант 3 не требует сохранения состояния, поэтому
системный уровень проверяет собранную логику и интеграцию, а не БД.

## Сценарии и соответствие тестам

| ID | Тест | Что проверяет |
|---|---|---|
| U1 | `unit/test_calculator.py::TestBaseTariff::test_u1_local_base_tariff_no_surcharge` | LOCAL, 4 кг → 300 |
| U2 | `TestBaseTariff::test_u2_base_tariff_depends_on_zone` | 300 / 500 / 800 по зонам |
| U3 | `TestWeightSurcharge::test_u3_*` | надбавка 50/кг свыше 5, границы 5.0/5.1 |
| U4 | `TestFreeDelivery::test_u4_*` | пороги 5000/8000 включительно, REMOTE не бесплатный |
| U5 | `TestWeightLimits::test_u5_*` | вес (0; 30], границы 0/30/30.01 |
| U6 | `TestPickupOnly::test_u6_*` | отказ PICKUP_ONLY, стоимость >= 0 |
| A1 | `api/test_offer_api.py::test_a1_successful_offer_local` | 200 + верное тело |
| A2 | `test_a2_pickup_only_item_refused` | отказ с причиной без стоимости |
| A3 | `test_a3_free_delivery_regional` | cost = 0 при пороге |
| A4 | `test_a4_weight_over_limit_refused` | отказ по весу |
| A5 | `test_a5_malformed_body_returns_422` | pydantic-валидация |
| A6 | `test_a6_geo_service_unavailable_graceful` | деградация вместо 500 |
| C1 | `contract/test_geo_client_contract.py::test_c1_request_format` | POST /classify, `{"address": ...}` |
| C2 | `test_c2_valid_zone_is_parsed_to_domain_enum` | парсинг зоны в enum |
| C3 | `test_c3_unknown_zone_is_contract_violation` | неизвестная зона — нарушение контракта |
| C4 | `test_c4_missing_zone_field_is_contract_violation` | ответ без zone — нарушение |
| C5 | `TestFailureContract::test_c5_*` | HTTP 500 / обрыв связи → GeoServiceUnavailable |
| S1 | `system/test_system.py::test_s1_happy_path` | сквозной успех, адрес доходит до Geo |
| S2 | `test_s2_pickup_only_end_to_end` | сквозной отказ PICKUP_ONLY |
| S3 | `test_s3_free_delivery_regional_end_to_end` | сквозная бесплатная доставка |
| S4 | `test_s4_overweight_end_to_end` | сквозной отказ по весу |
| S5 | `test_s5_stub_returns_invalid_zone` | нарушение контракта не роняет систему |
| S6 | `test_s6_geo_service_down` | Geo выключен → GEO_SERVICE_UNAVAILABLE |

## TDD-история

Реализация по Red → Green → Refactor: сначала падающий тест (`test: ... [Red]`),
затем минимальная реализация (`feat: ... [Green]`), затем чистка (`refactor: ...`).
Полная история: `git log --oneline --graph --all`.

Два содержательных PR:

1. `feat/delivery-calculator` — тарифы по зонам, надбавка за вес, границы веса (U1–U3, U5).
2. `feat/free-delivery-api` — бесплатная доставка, PICKUP_ONLY, публичный API,
   контракт и системные тесты (U4, U6, A1–A6, C1–C5, S1–S6).

## Как оформить PR на GitHub

```bash
# 1. Создайте пустой репозиторий на GitHub без README
# 2. Привяжите remote и запушьте три ветки:
git remote add origin git@github.com:<team>/delivery-service.git
git push -u origin main feat/delivery-calculator feat/free-delivery-api
# 3. Откройте PR 1: feat/delivery-calculator -> main, влейте его
# 4. Откройте PR 2: feat/free-delivery-api -> main, влейте его
# 5. Впишите ссылки на PR и хеш финального коммита в README и в отчёт
git commit -am "docs: ссылки на PR и итоговый хеш"
```
