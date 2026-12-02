# Roadmap: WISHENKA-423

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] `ai-tasks/WISHENKA-423/10-requirements.md` — бизнес- и функциональные требования к поддержке ссылок LEGO (`lego.com/es-es`)
- [x] **STEP 2: High-Level Architecture Design**
  - [x] `ai-tasks/WISHENKA-423/20-architecture.md` — архитектура поддержки `LegoRule` (`lego.com/es-es`)
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_lego_support.py`, `tests/cassettes/marketplaces/lego_product.yaml`, `tests/cassettes/marketplaces/lego_antibot.yaml`
- [x] **STEP 4: Development**
  - [x] Реализован и зарегистрирован `LegoRule` в `wishenka/items/marketplaces.py` (`_BUILTIN_RULES`, `__all__`), обновлён порядок `_BUILTIN_RULES` в `tests/test_temu_support.py`; `ruff check`, `ruff format --check` и `pytest` (492 passed) зелёные
- [x] **STEP 5: Code Cleanup**
- [x] **STEP 6: Observability**
- [x] **STEP 7: Technical Debt Analysis**
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/items.md` — документирован `LegoRule` (`WISHENKA-423`), обновлён каталог кассет (`32 -> 34`, `22 -> 24` synthetic, `16 -> 17` stores, `lego_product.yaml` и `lego_antibot.yaml`) и ограничения (`WISHENKA-481`)
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-423/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-423/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-423/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-423/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-423/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
