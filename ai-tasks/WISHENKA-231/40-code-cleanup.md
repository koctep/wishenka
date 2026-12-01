# WISHENKA-231: Code Cleanup Report

Объем: `wishenka/items/dialer.py`, изменения в `wishenka/items/ssrf.py`,
`tests/test_ssrf_connect_budget.py`, `tests/test_ssrf_connect_race.py`.

## Linter Fixes

Ошибок и предупреждений не было: `make analyze` (Ruff, проверка формата, Mypy) чист до и после
правок.

## Code Formatting

Изменения форматирования не потребовались:

- [x] Автоматическое форматирование: `ruff format --check` без замечаний
- [x] Отступы и выравнивание: без замечаний
- [x] Длина строк: в проверенных файлах нет строк длиннее 100 символов

## Code Cleanup

- Removed unused imports: 0
- Removed unused variables: 0; удален неиспользуемый параметр `**_` у `_Backend.__init__` в
  `tests/test_ssrf_connect_race.py`
- Removed commented-out code: не найден
- Removed debug prints: не найдены
- Обновлен устаревший docstring `tests/test_ssrf_connect_budget.py`: он называл тест красным
  repro и описывал прежнее поведение как текущее. Код теста не менялся.

## Validation Results

- [ ] All tests passed: нет, см. ниже
- [x] All tests have explicit timeout markers (`pytestmark = pytest.mark.timeout(30)`)
- [x] No merge conflicts
- [x] Syntax is valid
- [x] Types are correct (Mypy: 332 файла без замечаний)

Новые тесты `test_ssrf_connect_budget.py` и `test_ssrf_connect_race.py`: 40 passed.

Полный набор (`make test`): 3098 passed, 2 skipped, 3 failed.

- `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows` -
  известный отказ (WISHENKA-372), повторяется при отдельном запуске
- `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging` -
  известный отказ (WISHENKA-372), повторяется при отдельном запуске
- `tests/test_wishlist_touch_reorder_browser.py::test_handle_and_feedback_computed_styles` -
  известный нестабильный тест (WISHENKA-396 по записи в
  `ai-tasks/WISHENKA-286/60-tech-debt.md`), при отдельном повторном запуске прошел

## Commands

Из корня репозитория:

- `make analyze` - три запуска (до правок, после правки docstring, после всех правок)
- `td-log run test --task WISHENKA-231 -- .venv/bin/pytest` с двумя новыми файлами тестов
  (до удаления `**_`; полный набор запускался уже после)
- `td-log run test --task WISHENKA-231 -- make test`
- `td-log run test --task WISHENKA-231 -- .venv/bin/pytest` с тремя упавшими тестами

## Notes

- `tests/test_ssrf_connect_race.py` импортирует `_run_on_virtual_clock` из
  `tests/test_ssrf_connect_budget.py`; оставлено как есть.
- Производственный код на этом шаге не менялся.
