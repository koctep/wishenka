# WISHENKA-425: Failing Repro (Шаг 3)

## Созданные артефакты воспроизведения

- Тестовый модуль: [tests/test_carrefour_support.py](file:///home/src/tests/test_carrefour_support.py) (`pytestmark = pytest.mark.timeout(15)`, офлайн-стаб DNS `_offline_dns`, все строки `<= 100` символов)
- Синтетические кассеты (не записаны с живого сайта):
  - [tests/cassettes/marketplaces/carrefour_product_1p.yaml](file:///home/src/tests/cassettes/marketplaces/carrefour_product_1p.yaml) (200 OK, собственное предложение Carrefour 1P, `EUR`)
  - [tests/cassettes/marketplaces/carrefour_product_3p.yaml](file:///home/src/tests/cassettes/marketplaces/carrefour_product_3p.yaml) (200 OK, предложение маркетплейса 3P, `EUR`)
  - [tests/cassettes/marketplaces/carrefour_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/carrefour_antibot.yaml) (403 Forbidden)

## Команды и результаты запуска

### 1. Запуск красного набора `tests/test_carrefour_support.py`

```bash
td-log run test --task WISHENKA-425 -- .venv/bin/pytest tests/test_carrefour_support.py
```

Результат:
- Код возврата: `1`
- Сводка: **`60 failed, 24 passed in 0.44s`** (всего собрано `84` теста)
- Причина падений: отсутствие `CarrefourRule` в `wishenka.items.marketplaces` (`getattr(marketplaces, "CarrefourRule", None)` возвращает `None`, `MarketplaceRegistry.get_rule` не распознаёт `carrefour.es`/`www.carrefour.es`, отсутствуют нормализация URL, `product_identity`, `strict_pricing=True`, `requires_product_url=True` и `store_name_overrides_page=True`).

### 2. Проверка схемы кассет

```bash
.venv/bin/pytest tests/test_marketplace_cassettes.py -k test_cli_verify_never_uses_dns
```

Результат:
- Код возврата: `0`
- Сводка: **`1 passed, 28 deselected in 0.20s`** — схема всех кассет в `tests/cassettes/marketplaces/` (включая 3 новые кассеты `carrefour_*`) валидна.
