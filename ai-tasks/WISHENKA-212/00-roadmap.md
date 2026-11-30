# Roadmap: WISHENKA-212

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-212/00-roadmap.md` — task roadmap created, implementation language set to Python
  - `ai-tasks/WISHENKA-212/10-requirements.md` — business requirements, user stories, entities, scope, and acceptance criteria
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-212/20-architecture.md` — root-cause investigation & architecture design
- [x] **STEP 3: Failing Repro Test**
  - [x] *N/A — no behavioral change (900s timeout and 9 historical failures already resolved on HEAD)*
- [x] **STEP 4: Development**
  - [x] Verified no code changes required per `20-architecture.md`; `make analyze` passed (`ruff check`, `ruff format --check`, `mypy` on 309 files) and `td-log run test --task WISHENKA-212 -- .venv/bin/pytest tests/test_wish_lifecycle_stress.py tests/test_parallel_run_contract.py -v` passed (`23 passed in 6.23s`, zero regressions)
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-212/40-code-cleanup.md` — verified `make analyze` (`ruff check`, `ruff format --check`, `mypy` on 309 files) and targeted pytest run (`23 passed in 6.74s`); no code changes required
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-212/50-observability.md` — evaluated observability needs; no production logging or metrics changes required (no code changes in this task, existing test-runner diagnostics verified)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-212/60-tech-debt.md` — technical debt, test-suite hygiene (181/181 test files have `pytest.mark.timeout`), and non-blocking test-infrastructure observations documented
- [x] **STEP 8: Dev Docs**
  - `N/A` — `doc/dev/testing.md` (разделы «Параллельный запуск тестов (WISHENKA-166)» и «Стресс-тесты конкурентного жизненного цикла желаний (WISHENKA-102)») и `doc/dev/infrastructure.md` уже документируют `/dev/shm` в контейнере (`64 MiB` по умолчанию), порог `MIN_FREE_MB = 48 MiB`, откат на медленное хранилище (~16 мин, `--shm-size`) и `tests/test_wish_lifecycle_stress.py`; в `WISHENKA-212` код и конфигурация не менялись.
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-212/00-roadmap.md`
- `ai-tasks/WISHENKA-212/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-212/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-212/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-212/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-212/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
