# Roadmap: WISHENKA-418

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] `ai-tasks/WISHENKA-418/10-requirements.md` — бизнес- и функциональные требования к поддержке ссылок IKEA (`ikea.com/es/es`)
- [x] **STEP 2: High-Level Architecture Design**
  - [x] `ai-tasks/WISHENKA-418/20-architecture.md` — дизайн `IkeaRule` (`ikea.com/es/es`) и план тестирования
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_ikea_support.py`, `tests/cassettes/marketplaces/ikea_product.yaml`, `tests/cassettes/marketplaces/ikea_antibot.yaml`
- [x] **STEP 4: Development**
  - [x] Реализован и зарегистрирован `IkeaRule` в `wishenka/items/marketplaces.py` (`_BUILTIN_RULES`, `__all__`), обновлён `tests/test_temu_support.py`; все 489 тестов в `tests/test_ikea_support.py`, `tests/test_temu_support.py`, `tests/test_marketplace_cassettes.py` и проверки `ruff` зелёные
- [x] **STEP 5: Code Cleanup**
- [x] **STEP 6: Observability**
- [x] **STEP 7: Technical Debt Analysis**
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/items.md` — документированы `IkeaRule` (`WISHENKA-418`), `ingka.page.link` редиректы, известные ограничения (`WISHENKA-478`) и каталог кассет (`ikea_product.yaml`, `ikea_antibot.yaml`)
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-418/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-418/20-architecture.md`

### STEP 3: Failing Repro

- `tests/test_ikea_support.py`
- `tests/cassettes/marketplaces/ikea_product.yaml`
- `tests/cassettes/marketplaces/ikea_antibot.yaml`

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-418/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-418/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-418/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
