# WISHENKA-280: Code Cleanup Report

## Linter Fixes

Исправлять было нечего: `make analyze` прошёл без замечаний.

- `ruff check wishenka tests`: `All checks passed!`
- `ruff format --check wishenka tests`: `332 files already formatted`
- `mypy wishenka tests`: `Success: no issues found in 332 source files`

## Code Formatting

Изменений форматирования не потребовалось, `make format` не запускался.

- [ ] Automatic code formatting (не требовалось)
- [ ] Indentation and alignment fixes (не требовалось)
- [ ] Line length correction (не требовалось)

Строки длиннее 100 символов есть только в `tests/test_marketplace_cassettes.py` (12 строк).
Эта задача меняет в файле одну строку (вызов `_dns_cache.put`), и она в предел укладывается.
Остальные строки не трогались, Ruff их пропускает. В `ssrf.py`, двух других тестовых файлах и
артефактах задачи длинных строк нет.

## Code Cleanup

Просмотрен diff `wishenka/items/ssrf.py` и трёх тестовых файлов. Код и тесты не менялись.

- Removed unused imports: 0 (не найдены)
- Removed unused variables: 0 (переменная `port` в `test_preview_supported_routes.py` убрана ещё
  на шаге 4)
- Removed commented-out code: не найден; добавленные комментарии поясняют тесты
- Removed debug prints: не найдены (`print`, `breakpoint`, `pdb`, `TODO`, `FIXME` в добавленных
  строках отсутствуют)
- Старые вызовы `DNSCache.get`/`put` с портом в `wishenka/` и `tests/` не найдены

## Validation Results

- [ ] All tests passed: нет, 3166 passed, 2 skipped, 2 failed (известные падения, см. ниже)
- [x] All tests have explicit timeout markers: во всех трёх файлах есть модульный `pytestmark`
- [x] No merge conflicts: маркеров конфликтов нет, `git diff --check` чист
- [x] Syntax is valid
- [x] Types are correct: `mypy` без замечаний

Команда: `td-log run test --task WISHENKA-280 -- make test` (код выхода 2). Запускалась после
завершения `make analyze`.

Упавшие тесты, оба из `reminder_outbox` (WISHENKA-372):

- `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
- `tests/test_wishenka_181_observability.py`:
  `test_retention_purge_and_cleanup_cycle_structured_logging`

Нестабильные тесты WISHENKA-391, WISHENKA-395 и WISHENKA-396 в этом прогоне падений не дали.

## Notes

`doc/dev/items.md` пока описывает прежнее поведение. Это запланировано на шаг 8 (AC-21); код на
этом шаге и документация вне него не менялись. Найденные поиском места (номера строк текущие):

- строка 92: объединение запросов по `(host, port)`, а также якорь строк `DNSCache`;
- строки 218 и 1659: «512 `(host, port)` entries»;
- строки 236–238 и 243–244: ключ, сигнатуры `get`/`put`, ключ общей проверки;
- строка 1339: комментарий «per (host, port, active_networks)»;
- строка 1816: поле `evicted_port`; рядом проверить строку события `dns_cache_expired`.
