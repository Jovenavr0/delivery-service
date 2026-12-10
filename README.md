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

## Ответы публичного API

| Ситуация | Код | Тело |
|---|---|---|
| доставка возможна | 200 | `available=true, order_id, zone, weight_kg, cost` |
| бизнес-отказ (вес, PICKUP_ONLY) | 200 | `available=false, order_id, zone, weight_kg, reason, message` |
| Geo нарушил контракт (зона неизвестна) | 200 | `available=false, reason=UNKNOWN_ZONE` |
| некорректное тело запроса (pydantic) | 422 | описание ошибок схемы |
| несуществующий адрес (Geo вернул 404) | 422 | `detail` о неверном адресе |
| Geo Service недоступен | 503 | `detail: "Сервис определения зоны недоступен"` |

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
| U1 | `unit/test_calculator.py::test_u1_valid_weight_boundaries_calculated` | LOCAL, 4/5/30 кг — расчёт стоимости (30 кг → 1550) |
| U2 | `TestBaseTariff::test_u2_base_tariff_depends_on_zone` | 300 / 500 / 800 по зонам |
| U3 | `TestWeightLimits::test_u3_*` | вес -1/0/30.01/31 — отказ с понятной причиной |
| U4 | `TestFreeDelivery::test_u4_*` | пороги 5000/8000 включительно, REMOTE не бесплатный |
| U5 | `TestWeightSurcharge::test_u5_*` | надбавка 50/кг свыше 5, границы 5.0/5.1/6.2/8 |
| U6 | `TestPickupOnly::test_u6_*` | отказ PICKUP_ONLY, стоимость >= 0 |
| A1 | `api/test_offer_api.py::test_a1_successful_offer_local` | 200 + верное тело |
| A2 | `test_a2_pickup_only_item_refused` | отказ с причиной, зоной и весом |
| A3 | `test_a3_invalid_schema_returns_422` | 422 без обязательного поля address |
| A4 | `test_a4_geo_service_unavailable_returns_503` | 503 при недоступности Geo |
| A5 | `test_a5_unknown_address_returns_422` | 422 на несуществующий адрес |
| A6 | `test_a6_free_delivery_regional` | cost = 0 при пороге |
| A7 | `test_a7_weight_over_limit_refused` | отказ по весу |
| C1 | `contract/test_geo_client_contract.py::test_c1_request_format` | POST /classify, `{"address": ...}` |
| C2 | `test_c2_valid_zone_is_parsed_to_domain_enum` | парсинг зоны в enum |
| C3 | `test_c3_unknown_zone_is_contract_violation` | неизвестная зона — нарушение контракта |
| C4 | `test_c4_missing_zone_field_is_contract_violation` | ответ без zone — нарушение |
| C5 | `test_c5_unknown_address_raises_address_not_found` | 404 от Geo → GeoAddressNotFound |
| C6 | `TestFailureContract::test_c6_*` | HTTP 500 / обрыв связи → GeoServiceUnavailable |
| S1 | `system/test_system.py::test_s1_successful_offer_end_to_end` | 8.5 кг / REGIONAL / 3300 → 700, адрес доходит до Geo |
| S2 | `test_s2_free_delivery_local_end_to_end` | 11 кг / LOCAL / 5100 → 0 |
| S3 | `test_s3_overweight_refused_end_to_end` | 31 кг → отказ с зоной и весом |
| S4 | `test_s4_pickup_only_refused_end_to_end` | отказ PICKUP_ONLY с зоной и весом |
| S5 | `test_s5_stub_returns_invalid_zone` | нарушение контракта не роняет систему |
| S6 | `test_s6_geo_service_down` | Geo выключен → 503 |
| S7 | `test_s7_unknown_address_end_to_end` | несуществующий адрес → 422 |

## TDD-история

Реализация по Red → Green → Refactor: сначала падающий тест (`test: ... [Red]`),
затем минимальная реализация (`feat: ... [Green]`), затем чистка (`refactor: ...`).
Полная история: `git log --oneline --graph --all`.

Два содержательных PR:

1. `feat/delivery-calculator` — тарифы по зонам, надбавка за вес, границы веса
   (базовые unit-сценарии тарифов и границ веса).
2. `feat/free-delivery-api` — бесплатная доставка, PICKUP_ONLY, публичный API,
   контракт и системные тесты, плюс синхронизация сценариев с черновиком
   отчёта (зона/вес в отказе, 503 при недоступности Geo, 422 на неверный адрес).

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
