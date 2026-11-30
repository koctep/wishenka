# Roadmap: WISHENKA-96

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-96/10-requirements.md` — business requirements, user stories, scope, constraints, and acceptance criteria
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-96/20-architecture.md` — architectural design, module decomposition, interfaces, and Step 3 failing-repro plan
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_marketplace_rules_config.py`
- [x] **STEP 4: Development**
  - [x] Iteration 1: Added `pyyaml>=6.0` to `pyproject.toml` and implemented `wishenka/items/rules_config.py` (Pydantic v2 schemas, YAML/JSON loader, `MarketplaceRulesSnapshot`, `MarketplaceRulesManager` with atomic snapshot swap, stat-based polling, and fault-tolerant fallback)
  - [x] Iteration 2: Integrated `MarketplaceRulesManager` into `MarketplaceRegistry` (`wishenka/items/marketplaces.py`) preserving all existing symbols/defaults, and prioritized `MarketplaceRegistry.derive_store_name` before `KNOWN_STORES` in `wishenka/items/parser.py`
  - [x] Iteration 3: Added `Settings` fields in `wishenka/config.py` and wired `MarketplaceRegistry.configure` + `watch_marketplace_rules` background task in FastAPI `lifespan` (`wishenka/web/app.py`)
  - [x] Iteration 4: Expanded `tests/test_marketplace_rules_config.py` (9 tests covering YAML/JSON loading, hot-reload, invalid config fallback + error logging, missing file fallback, `parser.derive_store_name` precedence, `value_rules`, programmatic `register()`, and background watcher); verified `make analyze` (`ruff` + `mypy`) and `make test`
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-96/40-code-cleanup.md` — static analysis (`make analyze`), formatting, cleanup verification, and test validation results
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-96/50-observability.md` — observability review, added watcher lifecycle & structured error/info logging (`wishenka/web/app.py`, `wishenka/items/rules_config.py`), and `caplog` contract tests (`tests/test_marketplace_rules_config.py`)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-96/60-tech-debt.md` — technical debt analysis (shortcuts, code quality, missing edge-case tests, performance notes, follow-up tasks, and pre-existing `WISHENKA-372` reference)
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md` — documented external YAML/JSON marketplace & tracking rules (`wishenka/items/rules_config.py`, `MarketplaceRulesManager`, `MarketplaceRegistry`, `ConfiguredMarketplaceRule`), schema/defaults, `derive_store_name` precedence, `Settings` fields, FastAPI `lifespan` watcher (`watch_marketplace_rules`), observability events, and troubleshooting
  - `doc/dev/infrastructure.md` — added `WISHENKA_MARKETPLACE_RULES_*` parameters to the configuration table
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-96/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-96/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-96/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-96/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-96/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
