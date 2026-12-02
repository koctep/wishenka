# Roadmap: WISHENKA-424

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] `ai-tasks/WISHENKA-424/10-requirements.md` — бизнес- и функциональные требования к поддержке ссылок Apple (`apple.com/es`)
- [x] **STEP 2: High-Level Architecture Design**
  - [x] `ai-tasks/WISHENKA-424/20-architecture.md` — архитектура поддержки ссылок Apple (`apple.com/es`) и дизайн `AppleRule`
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_apple_support.py`
  - [x] `tests/cassettes/marketplaces/apple_product.yaml`
  - [x] `tests/cassettes/marketplaces/apple_antibot.yaml`
- [x] **STEP 4: Development**
  - [x] Реализован `AppleRule` в `wishenka/items/marketplaces.py` (зарегистрирован в `_BUILTIN_RULES` и `__all__`), обновлён порядок `_BUILTIN_RULES` в `tests/test_temu_support.py`; все тесты `test_apple_support.py`, `test_temu_support.py` и `test_marketplace_cassettes.py` зелёные.
- [x] **STEP 5: Code Cleanup**
  - [x] `ai-tasks/WISHENKA-424/40-code-cleanup.md`
- [x] **STEP 6: Observability**
- [x] **STEP 7: Technical Debt Analysis**
  - [x] `ai-tasks/WISHENKA-424/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-424/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-424/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-424/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-424/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-424/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
