# WISHENKA-279: Code Cleanup Report

Область проверки: `wishenka/items/ssrf.py`, `tests/test_dns_cache.py`,
`ai-tasks/WISHENKA-279/`. Код и тесты на шаге 5 не менялись: исправлять оказалось нечего.

## Linter Fixes

Исправлений нет.

`make analyze` завершился с кодом 0:

- Ruff: `All checks passed!`
- проверка формата Ruff: `332 files already formatted`
- Mypy: `Success: no issues found in 332 source files`

## Code Formatting

Изменения форматирования не вносились, `make format` не запускался.

- [ ] Automatic code formatting: не требовалось, `ruff format --check` без замечаний
- [x] Indentation and alignment: табуляций и `CR` нет
- [x] Line length: в проверенных файлах нет строк длиннее 100 символов

Пробелов в конце строк и лишних пустых строк в конце файлов нет, `git diff --check` проходит.

## Code Cleanup

- Removed unused imports: 0
- Removed unused variables: 0
- Removed commented-out code: не найден (просмотрен diff)
- Removed debug prints: `print(`, `breakpoint(`, `pdb` в двух файлах кода не найдены
- `TODO`, `FIXME`, `XXX` в двух файлах кода не найдены
- Мёртвого кода в diff не найдено: общий `Future` и `asyncio.shield` в `ssrf.py` удалены целиком

## Validation Results

- [ ] All tests passed: 3123 passed, 2 skipped, 2 failed (известные отказы, см. ниже)
- [x] All tests have explicit timeout markers: `pytestmark` с `timeout(30)` в
  `tests/test_dns_cache.py`
- [x] No merge conflicts
- [x] Syntax is valid
- [x] Types are correct: Mypy без замечаний

Полный прогон: `td-log run test --task WISHENKA-279 -- make test`, код возврата 2, 217 с.

Отказы (`reminder_outbox`, известны до задачи, WISHENKA-372):

- `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
- `tests/test_wishenka_181_observability.py::`
  `test_retention_purge_and_cleanup_cycle_structured_logging`

Базовый прогон на шаге 5 не повторялся. Нестабильные WISHENKA-391/395/396 в этом прогоне не
проявились.

Точечный прогон DNS и SSRF: 226 passed.

```sh
td-log run test --task WISHENKA-279 -- .venv/bin/pytest -n 0 -q -p no:cacheprovider \
  tests/test_dns_cache.py tests/test_ssrf_*.py
```

Предупреждения pytest (7 в полном прогоне) относятся к `fastapi.testclient` и адаптеру даты
`sqlite3` в `aiosqlite`, не к изменённым файлам.

## Notes

- В `ssrf.py` рядом стоят `import contextlib` и `from contextlib import contextmanager`. Ruff это
  принимает, оставлено без изменений.
- Тестами не покрыты: отдельная копия списка для каждого ожидающего, отмена через `anyio`
  cancel scope и `asyncio.timeout`. Это не дефект чистки, вопрос для Step 7.
- Описание single-flight в `doc/dev/items.md` по плану архитектуры обновляется на Step 8.
- Проверки выполнены на Python 3.13; на Python 3.12 (образ в `Dockerfile`) не запускались.
