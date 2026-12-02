# Roadmap: WISHENKA-483

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - Созданы требования: `ai-tasks/WISHENKA-483/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - Создана архитектура: `ai-tasks/WISHENKA-483/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_decathlon_support.py` (10 новых тест-кейсов падают по ожидаемой причине; отчёт: `ai-tasks/WISHENKA-483/25-failing-repro.md`)
- [x] **STEP 4: Development**
  - [x] Обновлён `DecathlonRule` в `wishenka/items/marketplaces.py`: добавлены `_DECATHLON_NEW_ID_RE`, `_DECATHLON_NEW_VARIANT_RE` и `DecathlonRule._extract_pid` для поддержки `/es/p/<slug>/<id>/c<variant>`, `/p/<slug>/<id>/c<variant>`, `/es/p/<slug>/<id>` и `/p/<slug>/<id>` с сохранением legacy-формата; `tests/test_decathlon_support.py` (74 passed) и `make test` (4804 passed, 2 skipped) зелёные.
- [x] **STEP 5: Code Cleanup**
  - Отчёт: `ai-tasks/WISHENKA-483/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - Отчёт: `ai-tasks/WISHENKA-483/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - Отчёт: `ai-tasks/WISHENKA-483/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - Обновлена документация: `doc/dev/items.md`
  - Отчёт: `ai-tasks/WISHENKA-483/70-dev-docs.md`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-483/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-483/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-483/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-483/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-483/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
