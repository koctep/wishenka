# WISHENKA-300: Code Cleanup Report

Область проверки: `wishenka/web/static/settings.js`,
`tests/test_settings_characterization_browser.py`, `ai-tasks/WISHENKA-300/`.
Код и тесты на шаге 5 не менялись: исправлять оказалось нечего.

## Linter Fixes

Исправлений нет.

- `make analyze` (Ruff, проверка формата Ruff, Mypy): замечаний нет.
- `node --check wishenka/web/static/settings.js`: синтаксис корректен.
- В репозитории нет конфигурации JavaScript-линтера. Выполнен разовый прогон ESLint 6.4.0 с
  временным конфигом вне репозитория: `eslint:recommended`, `no-var`, `prefer-const`, `eqeqeq`,
  `no-console`, `no-shadow`, `no-use-before-define`, `max-len` 100. Прогнаны копии базовой
  (`HEAD`) и новой версии `settings.js`.
- Сработало только правило `require-atomic-updates`: 10 замечаний на базовой версии, 7 на новой.
  Одно относится к флагу в `singleFlight` (проверка и установка флага идут до первого `await`),
  шесть к обработчикам удаления аккаунта (их повторный вход закрыт `deletionBusy`). Замечания
  сочтены ложными, код не менялся.

## Code Formatting

Изменения форматирования не вносились.

- [ ] Automatic code formatting: для Python проверено `ruff format --check` (без замечаний);
  форматтера JavaScript в репозитории нет, `prettier` не установлен
- [x] Indentation and alignment: проверено чтением, табуляций и `CR` нет
- [x] Line length: в коде и тестах нет строк длиннее 100 символов

Пробелов в конце строк в проверенных файлах нет, `git diff --check` проходит.

## Code Cleanup

- Removed unused imports: 0
- Removed unused variables: 0
- Removed commented-out code: не найден
- Removed debug prints: `console.*`, `debugger`, `print(`, `breakpoint(` не найдены
- `TODO`, `FIXME`, `XXX` не найдены
- Запасные тексты `text(...)` (WISHENKA-392): набор из 22 пар «ключ, текст» совпадает с `HEAD`

## Validation Results

- [ ] All tests passed: 3059 passed, 2 skipped, 2 failed (известные отказы, см. ниже)
- [x] All tests have explicit timeout markers: `pytestmark` с `timeout(45)` в новом модуле
- [x] No merge conflicts
- [x] Syntax is valid
- [x] Types are correct: Mypy без замечаний (JavaScript не типизируется)

Прогон: `td-log run test --task WISHENKA-300 -- make test`, код возврата `make` 2.

Отказы (`reminder_outbox`, WISHENKA-372):

- `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
- `tests/test_wishenka_181_observability.py::`
  `test_retention_purge_and_cleanup_cycle_structured_logging`

Нестабильные WISHENKA-391/395/396 в этом прогоне не проявились.

Модули настроек в том же прогоне:

| Модуль | Passed |
| ------ | -----: |
| `test_settings_characterization_browser.py` | 112 |
| `test_personal_settings_browser.py` | 39 |
| `test_settings_switch_browser.py` | 33 |
| `test_csp_inline_removal_repro.py` | 7 |
| `test_receipt_static_script.py` | 14 |

sha256 характеризационного модуля совпадает с записанным на шаге 4
(`669cdeb8081057f6ea84c30a27d031e61b15a5c655ef7c79182cdfbba57ce09f`).

## Notes

- Однострочный `if ... else` в `refreshDisabled` и перенос аргументов `queues.set` есть и в
  `HEAD`. Они оставлены как есть, чтобы не смешивать переработку с правкой стиля.
