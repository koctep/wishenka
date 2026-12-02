# Roadmap: WISHENKA-420

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] `ai-tasks/WISHENKA-420/10-requirements.md` — бизнес- и функциональные требования к поддержке ссылок Zalando (`zalando.es`)
- [x] **STEP 2: High-Level Architecture Design**
  - [x] `ai-tasks/WISHENKA-420/20-architecture.md` — высокоуровневый дизайн `ZalandoRule` для `zalando.es`
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_zalando_support.py`, `tests/cassettes/marketplaces/zalando_product.yaml`, `tests/cassettes/marketplaces/zalando_antibot.yaml` — красные офлайн-тесты и синтетические кассеты для `ZalandoRule` (`zalando.es`)
- [x] **STEP 4: Development**
  - [x] Реализован `ZalandoRule` в `wishenka/items/marketplaces.py` (зарегистрирован в `_BUILTIN_RULES` и `__all__`, переиспользует `_parse_safe_path_url` и хелперы `BaseMarketplaceRule`) и обновлён `tests/test_temu_support.py`; все 491 тест (`test_zalando_support.py`, `test_temu_support.py`, `test_marketplace_cassettes.py`) и `ruff check` / `ruff format --check` пройдены.
- [x] **STEP 5: Code Cleanup**
  - [x] `ai-tasks/WISHENKA-420/40-code-cleanup.md` — проверка форматирования, линтера, типов, длины строк (`<= 100`) и прогон тестов (`make analyze` и 491 тест без замечаний)
- [x] **STEP 6: Observability**
  - [x] `ai-tasks/WISHENKA-420/50-observability.md` — проверено структурированное логирование `ZalandoRule` (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`) без утечки PII/сырых URL
- [x] **STEP 7: Technical Debt Analysis**
  - [x] `ai-tasks/WISHENKA-420/60-tech-debt.md` — анализ технического долга для `ZalandoRule` (`zalando.es`)
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/items.md` — документирован `ZalandoRule` (`zalando.es`), обновление каталога кассет (`30 -> 32`, `15 -> 16` магазинов) и известные ограничения (`WISHENKA-480`)
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-420/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-420/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-420/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-420/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-420/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
