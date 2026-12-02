# Roadmap: WISHENKA-417

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [/] `ai-tasks/WISHENKA-417/10-requirements.md` — бизнес- и функциональные требования к поддержке ссылок Decathlon (`decathlon.es`)
- [x] **STEP 2: High-Level Architecture Design**
  - [/] `ai-tasks/WISHENKA-417/20-architecture.md` — архитектура поддержки ссылок Decathlon (`decathlon.es`)
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_decathlon_support.py`
  - `tests/cassettes/marketplaces/decathlon_product.yaml`
  - `tests/cassettes/marketplaces/decathlon_antibot.yaml`
- [x] **STEP 4: Development**
  - [x] Implemented `DecathlonRule` in `wishenka/items/marketplaces.py` (registered in `_BUILTIN_RULES`, exported in `__all__`) and updated `_BUILTIN_RULES` order assertion in `tests/test_temu_support.py`
- [x] **STEP 5: Code Cleanup**
- [x] **STEP 6: Observability**
- [x] **STEP 7: Technical Debt Analysis**
- [x] **STEP 8: Dev Docs**
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-417/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-417/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-417/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-417/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-417/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
