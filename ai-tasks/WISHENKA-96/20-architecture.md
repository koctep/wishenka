# WISHENKA-96: Конфигурируемые правила маркетплейсов и параметры отслеживания

## Research

В ходе анализа кодовой базы изучены текущая реализация распознавания маркетплейсов, очистки URL, конфигурации приложения и жизненного цикла FastAPI:

1. **Текущая реализация правил маркетплейсов (`wishenka/items/marketplaces.py`)**:
   - Параметры отслеживания захардкожены в модульных константах `TRACKING_QUERY_PREFIXES = ("utm_",)` и `TRACKING_QUERY_KEYS = {"targeturl", "clid", "src", "promo", "track", "_ref", "ref", "fbclid", "gclid", "yclid", "dclid", "sub_id", "_bqv_"}`.
   - Правило `from=share*` захардкожено в `clean_url()` (`key_lower == "from" and (val_lower.startswith("share") or "share" in val_lower)`).
   - Классы правил (`OzonRule`, `WildberriesRule`, `YandexMarketRule`, `AvitoRule`, `MegamarketRule`), наследующие `BaseMarketplaceRule`, реализуют `MarketplaceRule` (`Protocol`) и жёстко заданы в списке `MarketplaceRegistry._rules`.
   - `clean_url(url)` и `MarketplaceRegistry.get_rule(url_or_domain)` логируют события `marketplace_url_cleaned` (INFO) и `marketplace_rule_matched` (DEBUG) на логгер `wishenka.items`.

2. **Точки вызова и обратная совместимость**:
   - `wishenka/items/__init__.py` реэкспортирует `MarketplaceRegistry`, `MarketplaceRule`, `OzonRule`, `WildberriesRule`, `YandexMarketRule`, `AvitoRule`, `MegamarketRule`, `clean_url`.
   - `wishenka/items/service.py` вызывает `clean_url()` и `derive_store_name()`.
   - `wishenka/items/cassettes.py` вызывает `clean_url()`.
   - `wishenka/items/parser.py` в `derive_store_name()` сначала проверяет статический словарь `KNOWN_STORES`, и только затем обращается к `MarketplaceRegistry.derive_store_name(base_url)`. Чтобы конфигурируемые правила маркетплейсов могли переопределять или дополнять встроенные названия магазинов, `MarketplaceRegistry.derive_store_name(base_url)` должен проверяться **до** `KNOWN_STORES` (а `KNOWN_STORES` останется фолбэком для прочих магазинов вроде Lamoda, AliExpress, Amazon, DNS и т.д.).
   - `tests/test_metadata_extractor_service.py` проверяет наличие всех перечисленных классов в `wishenka.items.marketplaces`, обратную совместимость доменов 5 маркетплейсов, очистку трекинг-параметров и события логирования.

3. **Конфигурация, зависимости и жизненный цикл (`wishenka/config.py`, `wishenka/web/app.py`, `pyproject.toml`)**:
   - Приложение использует `pydantic>=2.10.0` и `pydantic-settings>=2.6.0` (переменные окружения с префиксом `WISHENKA_`).
   - `PyYAML` (`import yaml`) уже используется в `wishenka/items/cassettes.py` и `tests/test_marketplace_cassettes.py` (с `# type: ignore[import-untyped]`), но явно не перечислен в `pyproject.toml` `dependencies` — следует добавить `pyyaml>=6.0` в `pyproject.toml`.
   - В `wishenka/web/app.py` (`lifespan`) уже используется паттерн запуска и корректного завершения фоновых `asyncio.Task` (например, `background_cleanup_worker`).

4. **Выбор механизма hot-reloading**:
   - Использование нативных OS-наблюдателей (`watchdog` / `inotify`) усложняет переносимость (bind-mounts в Docker, атомарная замена файлов через `rename`/`os.replace` в редакторах, тестовые среды).
   - Опрос метаданных файла (`os.stat` по `(st_mtime_ns, st_size, st_ino)`) в лёгком фоновом `asyncio`-воркере (а также метод принудительной/синхронной проверки для тестов и CLI) не требует новых внешних зависимостей, устойчив к атомарным переименованиям файлов и не добавляет файлового I/O на горячий путь обработки HTTP-запросов.

---

## Implementation Plan

1. **Зависимости и настройки (`pyproject.toml`, `wishenka/config.py`)**:
   - Добавить `pyyaml>=6.0` в `dependencies` в `pyproject.toml`.
   - Добавить в `Settings` (`wishenka/config.py`) настройки:
     - `marketplace_rules_path: str | None = None` (`WISHENKA_MARKETPLACE_RULES_PATH`)
     - `marketplace_rules_hot_reload_enabled: bool = True`
     - `marketplace_rules_reload_interval_seconds: float = Field(default=5.0, gt=0)`

2. **Схема конфигурации, валидация и снимок правил (`wishenka/items/rules_config.py`)**:
   - Создать Pydantic-модели для валидации YAML/JSON-конфига: `TrackingValueRuleConfig`, `TrackingConfig`, `MarketplaceRuleConfig`, `MarketplaceRulesFileConfig`.
   - Реализовать загрузчик и парсер YAML/JSON (`load_rules_config_from_file(path: Path)`) с безопасным `yaml.safe_load` / `json.loads` и строгой валидацией.
   - Определить неизменяемый снимок `MarketplaceRulesSnapshot` (frozen dataclass с `tuple` и `frozenset`), а также `DEFAULT_RULES_SNAPSHOT` / функцию построения дефолтного снимка, полностью эквивалентного текущим правилам.
   - Реализовать `MarketplaceRulesManager`, управляющий текущим активным снимком, сериализацией перезагрузок (`threading.Lock` для писателей, lock-free чтение ссылки на снимок для потребителей), отслеживанием `stat`-сигнатуры файла `(st_mtime_ns, st_size, st_ino)` и отказоустойчивым фолбэком на последний валидный снимок при ошибках.

3. **Интеграция в `wishenka/items/marketplaces.py` и `wishenka/items/parser.py`**:
   - Добавить `ConfiguredMarketplaceRule(BaseMarketplaceRule)`, принимающий `store_name`, `domains`, `store_icon_url`.
   - Обновить `clean_url(url)` и методы `MarketplaceRegistry` (`get_rule`, `derive_store_name`, `clean_url`, `register`), чтобы они читали актуальный `MarketplaceRulesSnapshot` из `MarketplaceRulesManager`.
   - Добавить в `MarketplaceRegistry` методы управления (`configure`, `reload`, `reset_to_defaults`, `get_manager`) для удобной инициализации и тестирования.
   - Сохранить все существующие классы (`OzonRule`, `WildberriesRule`, `YandexMarketRule`, `AvitoRule`, `MegamarketRule`, `BaseMarketplaceRule`, `MarketplaceRule`) и константы (`TRACKING_QUERY_PREFIXES`, `TRACKING_QUERY_KEYS`) для полной обратной совместимости.
   - В `wishenka/items/parser.py` (`derive_store_name`) проверять `MarketplaceRegistry.derive_store_name(base_url)` перед `KNOWN_STORES`.

4. **Фоновый hot-reload воркер и жизненный цикл (`wishenka/web/app.py`)**:
   - Реализовать асинхронный цикл наблюдения `watch_marketplace_rules(...)` (периодическая проверка изменений файла через `asyncio.to_thread(manager.reload_if_changed)` и `asyncio.sleep(interval)`).
   - В `create_app` (`lifespan`): при старте инициализировать `MarketplaceRegistry` с `settings.marketplace_rules_path` и запускать задачу `marketplace_rules_reload_task` (если задан `marketplace_rules_path` и включён `marketplace_rules_hot_reload_enabled`); при завершении — корректно отменять задачу и сбрасывать состояние при необходимости.

5. **Тестирование**:
   - Проверить все существующие тесты (`tests/test_metadata_extractor_service.py` и др.).
   - Добавить комплексные тесты конфигурации, валидации, hot-reloading, атомарности и отказоустойчивости (YAML и JSON).

**Mandatory — Failing Repro (next Step 3):**
- **Файл теста**: `tests/test_marketplace_rules_config.py` (с модульным маркером `pytestmark = pytest.mark.timeout(10)` согласно `do-testing`).
- **Что проверяет (желаемое поведение)**:
  1. Загрузка правил из временного YAML-файла (`tmp_path / "rules.yaml"`) с новым маркетплейсом (например, `KazanExpress` с доменом `kazanexpress.ru`) и новым параметром отслеживания (`custom_track`, префикс `ad_`): `MarketplaceRegistry.derive_store_name("https://kazanexpress.ru/item/1")` возвращает `"KazanExpress"`, а `clean_url("https://kazanexpress.ru/item/1?custom_track=1&ad_id=2&keep=3")` возвращает `"https://kazanexpress.ru/item/1?keep=3"`.
  2. Hot-reloading: после изменения содержимого `rules.yaml` на диске (добавление нового домена/параметра) и срабатывания механизма перезагрузки (без перезапуска процесса) `clean_url` и `derive_store_name` немедленно отражают новые правила.
  3. Отказоустойчивость: при записи синтаксически некорректного YAML или невалидной структуры в `rules.yaml` и попытке перезагрузки активные правила не сбрасываются (продолжают работать на последнем валидном снимке), исключение не пробрасывается наружу, а в `caplog` фиксируется ошибка перезагрузки.
  4. Фолбэк при отсутствии файла: при указании несуществующего пути используются встроенные правила по умолчанию (Ozon, Wildberries, Яндекс Маркет, Авито, Мегамаркет, `utm_*`, `clid`, `from=share*`).
- **Как гарантировать падение до реализации (Red)**: тест импортирует/вызывает `MarketplaceRegistry.configure(...)` / `MarketplaceRegistry.reload()` (или настраивает `Settings(marketplace_rules_path=...)`), которых ещё нет в текущей кодовой базе, что даёт детерминированный `FAIL` без обращения к внешним сетевым ресурсам.
- **Последовательность**: Step 2 (архитектура) → Step 3 (написание и ревью красного теста) → Step 4 (реализация до зелёного состояния всех тестов).

---

## Architecture

### Общая схема модулей и взаимодействия

```mermaid
flowchart LR
    ConfigFile["External Rules File (YAML / JSON)"] -->|stat + read| Reloader["Background Reloader (asyncio task)"]
    Settings["Settings (wishenka/config.py)"] -->|path & interval| AppLifespan["FastAPI Lifespan (wishenka/web/app.py)"]
    AppLifespan -->|init & start/stop| Reloader
    AppLifespan -->|configure| Manager["MarketplaceRulesManager (wishenka/items/rules_config.py)"]
    Reloader -->|reload_if_changed| Manager
    Manager -->|validate via Pydantic| Validator["MarketplaceRulesFileConfig"]
    Validator -->|build immutable| Snapshot["MarketplaceRulesSnapshot (active ref)"]
    Snapshot -->|lock-free read| Registry["MarketplaceRegistry & clean_url (wishenka/items/marketplaces.py)"]
    Registry --> Service["ItemPreviewService / Parser / Cassettes"]
```

### Основные компоненты и зоны ответственности

1. **`wishenka/config.py` (`Settings`)**
   - Добавляет конфигурационные параметры пути к файлу правил, флага включения hot-reloading и интервала проверки изменений.
   - По умолчанию `marketplace_rules_path = None` (используются встроенные правила по умолчанию, полная обратная совместимость).

2. **`wishenka/items/rules_config.py` (новый модуль конфигурации и hot-reload)**
   - **Pydantic-схемы валидации**:
     - `TrackingValueRuleConfig`: `key: str`, `match: Literal["exact", "prefix", "contains"] = "contains"`, `values: tuple[str, ...]`.
     - `TrackingConfig`: `prefixes: tuple[str, ...]`, `keys: tuple[str, ...]`, `value_rules: tuple[TrackingValueRuleConfig, ...]`.
     - `MarketplaceRuleConfig`: `name: str`, `domains: tuple[str, ...]`, `icon_url: str | None = None`.
     - `MarketplaceRulesFileConfig`: `version: Literal[1] = 1`, `tracking: TrackingConfig`, `marketplaces: tuple[MarketplaceRuleConfig, ...]`.
     - Все строки ключей, префиксов и доменов нормализуются в lowercase при валидации; для доменов также удаляется ведущий `www.`. Пустые значения и некорректные типы отклоняются с `ValidationError`.
   - **Неизменяемый снимок (`MarketplaceRulesSnapshot`)**:
     - `tracking_prefixes: tuple[str, ...]`
     - `tracking_keys: frozenset[str]`
     - `tracking_value_rules: tuple[TrackingValueRuleConfig, ...]`
     - `rules: tuple[MarketplaceRule, ...]`
     - `source: str` (`"default"` или путь к файлу)
     - Неизменяемость структур гарантирует потокобезопасность и консистентность: потребители всегда видят либо старый снимок целиком, либо новый снимок целиком.
   - **Менеджер правил (`MarketplaceRulesManager`)**:
     - Хранит `_snapshot: MarketplaceRulesSnapshot` (текущий активный снимок), `_extra_rules: list[MarketplaceRule]` (для программно зарегистрированных правил через `MarketplaceRegistry.register`), `_path: Path | None`, `_last_stat: tuple[int, int, int] | None` (`(st_mtime_ns, st_size, st_ino)`), `_write_lock: threading.Lock`.
     - `get_snapshot() -> MarketplaceRulesSnapshot`: возвращает текущую ссылку на снимок без блокировок.
     - `configure(path: str | Path | None) -> bool`: устанавливает путь и выполняет первичную загрузку. При отсутствии файла или ошибке загрузки логирует предупреждение/ошибку и сохраняет встроенные правила по умолчанию (или текущий снимок). Возвращает `True` при успешной загрузке из файла, `False` при фолбэке.
     - `reload_if_changed() -> bool`: под `_write_lock` проверяет `os.stat(path)`. Если `(st_mtime_ns, st_size, st_ino)` не изменились — завершается без чтения файла. Если изменились — читает и валидирует файл, строит новый `MarketplaceRulesSnapshot` и атомарно заменяет `self._snapshot`. При любой ошибке (`OSError`, `yaml.YAMLError`, `json.JSONDecodeError`, `ValidationError`) логирует событие `marketplace_rules_reload_failed` и оставляет `self._snapshot` без изменений (не обновляя `_last_stat` на ошибочный или запоминая провальную сигнатуру только для предотвращения спама, либо оставляя прежний снимок).
     - `reload() -> bool`: принудительная перезагрузка файла без пропуска по `stat` (удобно для тестов и ручного вызова).

3. **`wishenka/items/marketplaces.py`**
   - Класс `ConfiguredMarketplaceRule(BaseMarketplaceRule)`: инициализируется полями `store_name`, `domains`, `store_icon_url`.
   - `clean_url(url: str) -> str`: получает `snapshot = _default_manager.get_snapshot()`, фильтрует query-параметры по `snapshot.tracking_prefixes`, `snapshot.tracking_keys` и `snapshot.tracking_value_rules`. Логика сопоставления `value_rules` поддерживает `exact`, `prefix` и `contains` (по умолчанию в дефолтной конфигурации `from` + `contains: ["share"]`, что покрывает и `startswith("share")`, и `"share" in val_lower`).
   - `MarketplaceRegistry`: делегирует `get_rule`, `derive_store_name`, `clean_url` в `_default_manager`; `register(rule)` добавляет программное правило в менеджер. Предоставляет фасадные методы `configure(path)`, `reload()`, `reload_if_changed()`, `reset_to_defaults()`.

4. **`wishenka/items/parser.py`**
   - В `derive_store_name(base_url, og_site_name=None, brand=None)` после проверки `og_site_name` и `brand` сначала вызывается `MarketplaceRegistry.derive_store_name(base_url)`, а затем (если правило не найдено) — фолбэк на `KNOWN_STORES` и домен.

5. **`wishenka/web/app.py`**
   - В `lifespan(app)`:
     - Вызывается `MarketplaceRegistry.configure(settings.marketplace_rules_path)` (если `None` — используются дефолты).
     - Если `settings.marketplace_rules_path` задан и `settings.marketplace_rules_hot_reload_enabled` истинно, запускается фоновая задача `marketplace_rules_reloader_worker(MarketplaceRegistry, settings.marketplace_rules_reload_interval_seconds)`, которая периодически вызывает `await asyncio.to_thread(MarketplaceRegistry.reload_if_changed)`.
     - При остановке приложения задача корректно отменяется (`cancel()` + `suppress(asyncio.CancelledError)`), а в тестах при необходимости состояние сбрасывается.

### Формат внешнего файла конфигурации (YAML / JSON)

Поддерживаются расширения `.yaml`, `.yml` (через `yaml.safe_load`) и `.json` (через `json.loads`; при неизвестном расширении — попытка YAML, который является надмножеством JSON):

```yaml
version: 1
tracking:
  prefixes:
    - "utm_"
  keys:
    - "targeturl"
    - "clid"
    - "src"
    - "promo"
    - "track"
    - "_ref"
    - "ref"
    - "fbclid"
    - "gclid"
    - "yclid"
    - "dclid"
    - "sub_id"
    - "_bqv_"
  value_rules:
    - key: "from"
      match: "contains"
      values:
        - "share"
marketplaces:
  - name: "Ozon"
    domains:
      - "ozon.ru"
      - "ozon.by"
      - "ozon.kz"
    icon_url: null
  - name: "Wildberries"
    domains:
      - "wildberries.ru"
      - "wb.ru"
    icon_url: null
  - name: "Яндекс Маркет"
    domains:
      - "market.yandex.ru"
      - "yandex.ru"
    icon_url: null
  - name: "Авито"
    domains:
      - "avito.ru"
      - "m.avito.ru"
      - "avito.st"
    icon_url: null
  - name: "Мегамаркет"
    domains:
      - "megamarket.ru"
      - "sbermegamarket.ru"
    icon_url: null
```

### Выбор архитектурных паттернов и обоснование

- **Immutable Snapshot + Atomic Reference Swap**: чтение правил на горячем пути (`clean_url`, `get_rule`) не использует блокировки и гарантирует, что ни один запрос не увидит частично обновлённый набор правил (например, обновлённые префиксы со старыми ключами).
- **Stat-based Polling в фоновой задаче**: простое, кроссплатформенное решение без нативных зависимостей (`watchdog`), корректно работающее с атомарным сохранением файлов (`os.replace`) и контейнерными томами, с нулевым I/O на пути обработки HTTP-запросов.
- **Pydantic Schema Validation**: единый для проекта механизм валидации структурных данных с понятными сообщениями об ошибках.

---

## Q&A

1. **Почему выбран stat-polling вместо `watchdog`?**
   *Ответ:* `watchdog` добавляет внешнюю зависимость с платформо-специфичными бэкендами (inotify/FSEvents/polling) и может терять события при некоторых способах монтирования файлов в контейнерах. Периодический `os.stat` в фоновой задаче с `asyncio.to_thread` надёжен, не требует новых зависимостей и не блокирует event loop.
2. **Что происходит, если в одном файле заданы только `marketplaces`, а `tracking` не указан (или наоборот)?**
   *Ответ:* Схема `MarketplaceRulesFileConfig` может использовать значения по умолчанию для опущенной секции или требовать явного задания (в дизайне задаём дефолтные значения для `tracking` и `marketplaces` на уровне Pydantic-модели, чтобы частичный конфиг тоже был валиден и предсказуем, при этом пустые списки при явном указании допустимы только если это осмысленно, а синтаксические/типовые ошибки отклоняются целиком).
3. **Не сломает ли это `KNOWN_STORES` в `wishenka/items/parser.py`?**
   *Ответ:* Нет. Проверка `MarketplaceRegistry.derive_store_name(base_url)` перед `KNOWN_STORES` гарантирует, что все 5 основных маркетплейсов и любые новые/переопределённые правила из конфига имеют приоритет, а остальные магазины (`Lamoda`, `Amazon`, `DNS` и т.д.) продолжают определяться через `KNOWN_STORES`.
