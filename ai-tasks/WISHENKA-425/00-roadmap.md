# Roadmap: WISHENKA-425

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] `ai-tasks/WISHENKA-425/10-requirements.md` — бизнес- и функциональные требования к поддержке ссылок Carrefour (`carrefour.es`)
- [x] **STEP 2: High-Level Architecture Design**
  - [x] `ai-tasks/WISHENKA-425/20-architecture.md` — архитектура `CarrefourRule`, схема модулей и план красных тестов для Шага 3
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_carrefour_support.py` + `tests/cassettes/marketplaces/carrefour_{product_1p,product_3p,antibot}.yaml` (`60 failed, 24 passed` до реализации `CarrefourRule`)
  - [x] `ai-tasks/WISHENKA-425/25-failing-repro.md` — отчёт о красном воспроизведении
- [x] **STEP 4: Development**
  - [x] Реализован `CarrefourRule` (константы `_CARREFOUR_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`) в `wishenka/items/marketplaces.py`; обновлён список `_BUILTIN_RULES` в `tests/test_temu_support.py`; целевые тесты `tests/test_carrefour_support.py` (`84 passed`) и полный прогон `make test` (`4794 passed, 2 skipped`) зелёные.
- [x] **STEP 5: Code Cleanup**
  - [x] `ai-tasks/WISHENKA-425/40-code-cleanup.md` — `make analyze` (ruff check, ruff format --check, mypy) и целевой прогон pytest (`476 passed`) зелёные, правок кода не потребовалось.
- [x] **STEP 6: Observability**
  - [x] `ai-tasks/WISHENKA-425/50-observability.md` — подтверждено покрытие существующим structured logging (`marketplace_url_cleaned` INFO, `marketplace_rule_matched` DEBUG, `_log_strict_price_event` DEBUG); `tests/test_carrefour_support.py` (`84 passed`) зелёные.
- [x] **STEP 7: Technical Debt Analysis**
  - [x] `ai-tasks/WISHENKA-425/60-tech-debt.md` — зафиксированы отсутствующие блокеры и неблокирующие элементы техдолга (`TD-1` High: проверка живых 1P/3P ответов `carrefour.es`, коротких ссылок и query-параметров; `TD-2` Medium: `CHALLENGE_SIGNATURES`; `TD-3`/`TD-4` Low: общий долг маркетплейсов и региональные домены/поддомены).
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/items.md` — задокументированы `CarrefourRule` (`carrefour.es` / `www.carrefour.es`, нормализация URL `.../<id>/p`, форматы ID `R-...` / `VC4A...` / SKU, 1P/3P и allowlist параметров, `strict_pricing=True`, анти-бот деградация, известные ограничения `WISHENKA-491`), обновлены списки `_BUILTIN_RULES` и каталог кассет (`39` YAML-файлов: `10` sanitized + `29` synthetic для `19` магазинов).
  - [x] `ai-tasks/WISHENKA-425/70-dev-docs.md` — отчёт о документации разработчика.
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-425/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-425/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-425/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-425/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-425/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
