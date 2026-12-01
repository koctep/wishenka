# Roadmap: WISHENKA-280

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-280/10-requirements.md` (посылка проверена: перенаправление `http` → `https`
    сейчас даёт 2 DNS-запроса)
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-280/20-architecture.md` (порт убирается из ключей кэша и общей проверки;
    из `DNSCache.get`/`put` параметр `port` удаляется)
- [x] **STEP 3: Failing Repro Test**
  - Красные тесты: `tests/test_dns_cache.py` (`TestDNSCacheSharedAcrossPorts`,
    `TestSharedCheckAcrossPorts`, `TestLogPortsAcrossPorts`, `TestCacheBlockLogAcrossPorts`);
    22 падают на текущем коде (число DNS-запросов, поля и тексты журнала).
  - Защитные тесты добавлены здесь же (`TestPortSharingGuards` и
    `test_different_forbidden_sets_never_share_check`), все зелёные; на шаге 4 их добавлять
    не нужно. Случай AC-19 «`ssrf_blocked` из кэша» проверяет `cache_revalidation=True` и
    потому красный.
- [x] **STEP 4: Development**
  - [x] `wishenka/items/ssrf.py`: ключи кэша и общей проверки без порта, `DNSCache.get`/`put`
    без `port`, у `dns_cache_expired` и `dns_cache_evicted` убраны поля и тексты порта
  - [x] Механические правки `get`/`put` в `tests/test_dns_cache.py`,
    `tests/test_preview_supported_routes.py` (убрана переменная `port`),
    `tests/test_marketplace_cassettes.py`; docstring «same host»
  - [x] Проверки: три затронутых тестовых файла 119 passed; `make test` 3166 passed, 2 skipped,
    2 failed (известные `reminder_outbox`, WISHENKA-372); `make analyze` без замечаний
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-280/40-code-cleanup.md`
  - Код и тесты не менялись; `make analyze` без замечаний
  - `make test`: 3166 passed, 2 skipped, 2 failed (известные `reminder_outbox`, WISHENKA-372)
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-280/50-observability.md`
  - Новых записей и полей нет, код и тесты не менялись
  - Выборочный `make test` (5 файлов DNS/SSRF): 260 passed
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-280/60-tech-debt.md`
  - Блокеров нет; предложены 3 задачи Low (не заведены); решение о приватности журнала ожидает
    пользователя и расширено этой задачей на разные порты
  - Код и тесты не менялись; `make test-bench`: 230,4 с при бюджете 120 с, 3166 passed,
    2 skipped, 2 failed (известные `reminder_outbox`, WISHENKA-372)
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md` (AC-21): ключи кэша и общей проверки по имени, сигнатуры и пример
    `DNSCache.get`/`put`, таблица событий, сопоставление записей, приватность журнала между
    портами (решение открыто и не одобрено, WISHENKA-404), якоря строк `ssrf.py`
  - `50-observability.md`: исправлены три формулировки из `60-tech-debt.md`
  - Код и тесты не менялись; проверены якоря `ssrf.py` и пример `DNSCache`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-280/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-280/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-280/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-280/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-280/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
