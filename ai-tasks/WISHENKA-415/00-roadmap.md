# Roadmap: WISHENKA-415

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-415/00-roadmap.md` — дорожная карта задачи и метаданные (язык: Python)
  - `ai-tasks/WISHENKA-415/10-requirements.md` — бизнес-требования, пользовательские сценарии, DoD, границы и допущения
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-415/20-architecture.md` — архитектура поддержки PcComponentes (`PcComponentesRule`, интеграция в парсер/сервис, план Step 3, принятые риски)
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_pccomponentes_support.py` — офлайн-тесты поддержки PcComponentes (красные до реализации `PcComponentesRule` в Шаге 4)
  - `tests/cassettes/marketplaces/pccomponentes_product.yaml` — синтетическая кассета 200 OK с OG + JSON-LD `Product` в `EUR`
  - `tests/cassettes/marketplaces/pccomponentes_antibot.yaml` — синтетическая кассета 403 Forbidden (anti-bot)
- [x] **STEP 4: Development**
  - [x] Реализован `PcComponentesRule` в `wishenka/items/marketplaces.py` (переиспользование хелперов `BaseMarketplaceRule`, `_parse_safe_path_url`, регистрация в `_BUILTIN_RULES` и экспорт в `__all__`), обновлён список `_BUILTIN_RULES` в `tests/test_temu_support.py`, зелёный прогон 1062 тестов и `make analyze`.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-415/40-code-cleanup.md` — отчёт о чистке кода, проверке `make analyze` (Ruff + Mypy) и прогоне 1062 тестов маркетплейсов
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-415/50-observability.md` — аудит наблюдаемости и логирования для поддержки PcComponentes
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-415/60-tech-debt.md` — анализ технического долга и остаточных рисков поддержки PcComponentes
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md` — документация поддержки PcComponentes (`PcComponentesRule`, `WISHENKA-415`), общего хелпера `_parse_safe_path_url`, кассет (`20 -> 22`) и известных ограничений (`WISHENKA-474`, `WISHENKA-475`)
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-415/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-415/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-415/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-415/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-415/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
