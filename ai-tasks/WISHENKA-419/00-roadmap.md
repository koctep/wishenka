# Roadmap: WISHENKA-419

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] `ai-tasks/WISHENKA-419/10-requirements.md` — бизнес- и функциональные требования к поддержке ссылок Zara (`zara.com/es`)
- [x] **STEP 2: High-Level Architecture Design**
  - [x] `ai-tasks/WISHENKA-419/20-architecture.md` — архитектура поддержки ссылок Zara (`zara.com/es`) и дизайн `ZaraRule`
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_zara_support.py`, `tests/cassettes/marketplaces/zara_product.yaml`, `tests/cassettes/marketplaces/zara_antibot.yaml` — красные офлайн-тесты и синтетические кассеты для `ZaraRule` (`zara.com/es`)
- [x] **STEP 4: Development**
  - [x] Реализован и зарегистрирован `ZaraRule` (`_BUILTIN_RULES`, `__all__`) в `wishenka/items/marketplaces.py`, обновлён `tests/test_temu_support.py`; `test_zara_support.py`, `test_temu_support.py` и `test_marketplace_cassettes.py` (491 тест) и `ruff` пройдены
- [x] **STEP 5: Code Cleanup**
  - [x] `ai-tasks/WISHENKA-419/40-code-cleanup.md` — аудит `git diff`, проверка длины строк (<= 100), `make analyze` (`ruff` + `mypy`) и 491 тест пройдены без правок
- [x] **STEP 6: Observability**
  - [x] `ai-tasks/WISHENKA-419/50-observability.md` — аудит структурированного логирования `ZaraRule` (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`) и отчёт по наблюдаемости
- [x] **STEP 7: Technical Debt Analysis**
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/items.md` — документация `ZaraRule` (`zara.com/es`), ограничений (`WISHENKA-479`) и каталога кассет (30 кассет, 15 магазинов)
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-419/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-419/20-architecture.md`

### STEP 3: Failing Repro

- `tests/test_zara_support.py`
- `tests/cassettes/marketplaces/zara_product.yaml`
- `tests/cassettes/marketplaces/zara_antibot.yaml`

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-419/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-419/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-419/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
