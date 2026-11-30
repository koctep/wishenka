# WISHENKA-357: Technical Debt Analysis

## Shortcuts Taken

- **Obsolete import-order workaround left in `tests/test_wishenka_335_shared_migration_runner.py` (lines 12–14)**: `20-architecture.md` noted optionally removing `import wishenka.auth.models  # noqa: F401` and its stale circular-import comment during Step 4. It was left untouched to keep the diff strictly scoped to `WISHENKA-357` production modules and the new regression test.
- **Test timeout raised from 10s to 30s**: `20-architecture.md` originally suggested `@pytest.mark.timeout(10)`, which Step 4 raised to `pytestmark = pytest.mark.timeout(30)` with `subprocess.run(..., timeout=25)` in `tests/test_wishlist_store_import_order.py` to avoid cold-import flakiness under parallel `pytest-xdist` load. This is a justified test-stability adjustment, not a production shortcut.

## Code Quality Issues

- **Production changes (`wishenka/auth/dependencies.py`, `wishenka/notices/store.py`)**: Clean. `_ReadTransactionStore` is a minimal `@runtime_checkable` `Protocol`, `WishlistStore` in `wishenka/notices/store.py` is guarded under `if TYPE_CHECKING:` with `from __future__ import annotations` active, and `make analyze` (`ruff check`, `ruff format --check`, `mypy`) reports 0 issues.
- **No structural duplication or hardcoded production values** introduced.

## Missing Tests

- **Timeout marker hygiene (verified compliant — no blockers)**: `tests/test_wishlist_store_import_order.py` declares module-level `pytestmark = pytest.mark.timeout(30)` and passes an explicit `timeout=25` to `subprocess.run(...)` inside `_run_python`.
- **Fallback `engine.connect()` branch in `_is_session_active` (`wishenka/auth/dependencies.py`, lines 62–69)**: `test_auth_dependencies_does_not_import_wishlist_store_at_runtime` exercises the `_ReadTransactionStore` (`read_transaction()`) branch, not the fallback `engine.connect()` branch when `wishlist_store` lacks `read_transaction`. Low risk since that fallback path was not modified by `WISHENKA-357`.

## Performance Concerns

- **Subprocess overhead in `tests/test_wishlist_store_import_order.py`**: The 8 tests (2 unit + 6 parametrized `CYCLE_MODULES` cases) each spawn a fresh `sys.executable -c ...` subprocess to guarantee an isolated `sys.modules` state. This is unavoidable for true import-order regression testing and is bounded by `timeout=25` / `pytestmark = pytest.mark.timeout(30)`.
- **Production runtime**: Removing `_wishlist_store_type()` eliminates a per-request deferred import lookup in `_is_session_active()`, replaced by a structural `isinstance(..., _ReadTransactionStore)` check. No performance regressions.

## Follow-up Tasks

- **NON-BLOCKER — cleanup**: Remove the obsolete `import wishenka.auth.models  # noqa: F401` workaround and its stale circular-import comment from `tests/test_wishenka_335_shared_migration_runner.py` (lines 12–14) once convenient. Jira: [WISHENKA-361](https://pypost.atlassian.net/browse/WISHENKA-361)
