# WISHENKA-357: Break the WishlistStore circular import that stops create_app

## Research

### Root Cause of the Circular Import

Inspecting the module import graph in `wishenka/` shows the 6-module import cycle described in the issue:

1. `wishenka/web/app.py` (lines 24, 47) imports `wishenka.notices.store.NoticeStore` before `wishenka.wishlists.store.WishlistStore`.
2. `wishenka/notices/store.py` (line 30) imports `from wishenka.wishlists.store import WishlistStore` at module top-level, even though `from __future__ import annotations` is enabled (line 3) and `WishlistStore` is only used in type annotations (`__init__` and `transactional_store`).
3. `wishenka/wishlists/store.py` (lines 58, 60) imports `WishlistRepository` from `wishenka.wishlists.repository` and `PendingCommitLog, WishlistService, flush_pending_commit_logs` from `wishenka.wishlists.service`.
4. `wishenka/wishlists/repository.py` (line 28) imports `PendingCommitLog, flush_pending_commit_logs` from `wishenka.wishlists.service`.
5. `wishenka/wishlists/service.py` (line 16) imports `from wishenka.auth.models import AuthenticatedUser`, which executes `wishenka/auth/__init__.py` first.
6. `wishenka/auth/__init__.py` (line 3) imports `wishenka.auth.dependencies`.
7. Originally, `wishenka/auth/dependencies.py` imported `from wishenka.wishlists.store import WishlistStore` at module top-level solely for an `isinstance(wishlist_store, WishlistStore)` check in `_is_session_active()` (line 57). When startup began at `wishenka.notices.store` (or `wishenka.wishlists.store`), `wishenka.wishlists.store` was still half-initialized when `wishenka.auth.dependencies` executed, raising `ImportError`.

### Current Baseline State (`HEAD` `6d54f2e`)

- Commit `5df3877` (`fix(auth): break the wishlist store import cycle`) already mitigated the immediate startup crash by replacing the top-level `WishlistStore` import in `wishenka/auth/dependencies.py` with a deferred loader `_wishlist_store_type()` (lines 22–26) called at request time inside `_is_session_active()`.
- Verified in this workspace with `.venv/bin/python`:
  - Importing each module in the cycle (`wishenka.notices.store`, `wishenka.wishlists.store`, `wishenka.wishlists.repository`, `wishenka.wishlists.service`, `wishenka.auth`, `wishenka.auth.dependencies`, `wishenka.web.app`) in isolation before `import wishenka.web.app` exits with code `0`.
  - `.venv/bin/pytest tests/test_bot_entry_repro.py -k test_anonymous_public_api_does_not_disclose_reservations -v` passes (`1 passed`).
- **Remaining architectural gaps**:
  1. `wishenka/auth/dependencies.py` still holds a runtime dependency (deferred via `_wishlist_store_type()`) on `wishenka.wishlists.store.WishlistStore` just to check whether `request.app.state.wishlist_store` provides `read_transaction()`.
  2. `wishenka/notices/store.py` still imports `wishenka.wishlists.store.WishlistStore` at runtime even though it is only used for static type annotations.
  3. `tests/test_wishenka_335_shared_migration_runner.py` (lines 12–14) still documents the old import-order workaround (`import wishenka.auth.models  # noqa: F401`).
  4. There is no dedicated automated regression test verifying load-order independence across all modules in the cycle and verifying that `wishenka.auth.dependencies` does not import `wishenka.wishlists.store` at runtime.

## Implementation Plan

1. **Decouple `wishenka.auth.dependencies` from `wishenka.wishlists.store` via structural typing**:
   - Replace `_wishlist_store_type()` and the deferred `from wishenka.wishlists.store import WishlistStore` import in `wishenka/auth/dependencies.py` with a `@runtime_checkable` `typing.Protocol` (`_ReadTransactionStore`) declaring `read_transaction(self) -> AbstractAsyncContextManager[AsyncConnection]`.
   - Use `isinstance(wishlist_store, _ReadTransactionStore)` in `_is_session_active()`, removing the `wishenka.auth -> wishenka.wishlists.store` runtime dependency entirely.
2. **Guard type-only `WishlistStore` import in `wishenka.notices.store`**:
   - Move `from wishenka.wishlists.store import WishlistStore` in `wishenka/notices/store.py` under `if TYPE_CHECKING:` (matching `wishenka/notices/fence.py` and `wishenka/wishlists/service.py`), since `from __future__ import annotations` is already active and `WishlistStore` is only used in type hints.
3. **Add automated load-order & decoupling regression tests**:
   - Add a test module under `tests/` verifying in fresh subprocesses that importing any module in the former cycle (`wishenka.notices.store`, `wishenka.wishlists.store`, `wishenka.wishlists.repository`, `wishenka.wishlists.service`, `wishenka.auth`, `wishenka.auth.dependencies`, `wishenka.web.app`) first allows `from wishenka.web.app import create_app` to succeed, and that `wishenka.auth.dependencies` never imports `wishenka.wishlists.store` at runtime (including during `_is_session_active`).
   - Clean up the obsolete `wishenka.auth.models` import workaround comment in `tests/test_wishenka_335_shared_migration_runner.py` if appropriate during Step 4.

**Mandatory — Failing Repro (next Step 3):**

- **Where it lives**: `tests/test_wishlist_store_import_order.py` (new unit/regression test module, with `@pytest.mark.timeout(10)` per `do-testing`).
- **What it asserts**:
  1. Importing `wishenka.auth.dependencies` and exercising `_is_session_active` with a store object that exposes `engine` and `read_transaction` does **not** load `wishenka.wishlists.store` into `sys.modules` (and `wishenka.notices.store` does not load `wishenka.wishlists.store` into `sys.modules` on import).
  2. In fresh Python subprocesses, importing each module in the former cycle (`wishenka.notices.store`, `wishenka.wishlists.store`, `wishenka.wishlists.repository`, `wishenka.wishlists.service`, `wishenka.auth`, `wishenka.auth.dependencies`) before `from wishenka.web.app import create_app` succeeds without `ImportError`.
- **How to force failure without live external deps**: Assertion (1) runs purely in-process / isolated subprocesses without SQLite files, network, or Telegram deps, and fails red against the current `HEAD` (`6d54f2e`) because `wishenka/auth/dependencies.py` still imports `wishenka.wishlists.store` via `_wishlist_store_type()` and `wishenka/notices/store.py` still imports `wishenka.wishlists.store` at module top-level.
- **Sequencing**: Research (Steps 1–2) -> write red test in Step 3 -> apply decoupling in Step 4 until green -> run existing suites (`tests/test_bot_entry_repro.py`, auth/wishlist/notice tests).

## Architecture

### Module Dependency Diagram

```mermaid
flowchart LR
    subgraph Before["Before (5df3877 runtime workaround)"]
        direction TB
        W1["wishenka.web.app"] --> N1["wishenka.notices.store"]
        N1 -->|"runtime import"| WS1["wishenka.wishlists.store"]
        WS1 --> WR1["wishenka.wishlists.repository"]
        WR1 --> WSV1["wishenka.wishlists.service"]
        WSV1 --> A1["wishenka.auth (__init__ / models)"]
        A1 --> AD1["wishenka.auth.dependencies"]
        AD1 -.->|"deferred runtime import\n_wishlist_store_type()"| WS1
    end

    subgraph After["Target (Acyclic Runtime Graph)"]
        direction TB
        W2["wishenka.web.app"] --> N2["wishenka.notices.store"]
        W2 --> WS2["wishenka.wishlists.store"]
        N2 -.->|"TYPE_CHECKING only"| WS2
        WS2 --> WR2["wishenka.wishlists.repository"]
        WR2 --> WSV2["wishenka.wishlists.service"]
        WSV2 --> A2["wishenka.auth (__init__ / models)"]
        A2 --> AD2["wishenka.auth.dependencies"]
        AD2 --> P2[" _ReadTransactionStore (Protocol)"]
    end
```

### Modules & Responsibilities

| Module | Responsibility | Runtime Dependency Change |
| --- | --- | --- |
| `wishenka/web/app.py` | FastAPI application factory (`create_app`), wiring stores, routers, middleware, and background workers. | Unchanged; can import `notices.store` and `wishlists.store` in any order. |
| `wishenka/notices/store.py` | Transactional outbox queue (`NoticeStore`) for gift/reminder notices. | Moves `WishlistStore` import under `if TYPE_CHECKING:`; keeps `WishlistStore` type annotations via `from __future__ import annotations`. |
| `wishenka/wishlists/store.py` | Transactional SQLite store (`WishlistStore`) providing `read_transaction()`, `execute()`, and `engine`. | Unchanged. |
| `wishenka/wishlists/repository.py` | Granular SQL queries/mutations (`WishlistRepository`) and commit-log flushing. | Unchanged. |
| `wishenka/wishlists/service.py` | Domain service (`WishlistService`) for lifecycle, access checks, and projections. | Unchanged. |
| `wishenka/auth/dependencies.py` | FastAPI auth dependencies (`get_current_user`, `_is_session_active`). | Replaces `_wishlist_store_type()` with `@runtime_checkable` `_ReadTransactionStore(Protocol)`; zero runtime import of `wishenka.wishlists.store`. |

### Architectural Patterns & Justification

- **Dependency Inversion via Structural Typing (`typing.Protocol`)**: Per Python (`lsr-python`) duck-typing and Dependency Injection principles, `wishenka.auth.dependencies` only needs the capability `read_transaction() -> AbstractAsyncContextManager[AsyncConnection]` from `request.app.state.wishlist_store`, not the concrete `WishlistStore` class. Defining a local `@runtime_checkable` `Protocol` in `wishenka/auth/dependencies.py` inverts the dependency so `auth` no longer depends on `wishlists` at runtime.
- **`TYPE_CHECKING`-guarded Type Annotations**: In `wishenka/notices/store.py`, `from __future__ import annotations` defers annotation evaluation, so guarding `from wishenka.wishlists.store import WishlistStore` under `if TYPE_CHECKING:` preserves full static type-checking (`mypy`) without creating a runtime import edge. This matches the existing pattern in `wishenka/notices/fence.py` and `wishenka/wishlists/service.py`.

### Main Interfaces

```python
# wishenka/auth/dependencies.py
@runtime_checkable
class _ReadTransactionStore(Protocol):
    def read_transaction(self) -> AbstractAsyncContextManager[AsyncConnection]: ...
```

- `_is_session_active(request: Request, settings: Settings, claims: SessionClaims) -> bool` checks `isinstance(wishlist_store, _ReadTransactionStore)` and enters `async with wishlist_store.read_transaction() as conn:`. If the state object only exposes `engine: AsyncEngine` without `read_transaction`, it falls back to the existing `engine.connect()` read-only path.
- `NoticeStore.__init__(self, store: WishlistStore, settings: Settings) -> None` and `NoticeStore.transactional_store -> WishlistStore` keep their exact signatures and runtime behavior.

## Q&A

- **Why not leave `_wishlist_store_type()` as-is since `5df3877` already fixed the crash?**
  `_wishlist_store_type()` is a local band-aid that still couples `wishenka.auth` to `wishenka.wishlists.store` at runtime and lacks an automated load-order regression test. Replacing it with a `Protocol` and guarding `notices.store`'s type-only import makes the runtime module graph strictly acyclic and adds permanent regression coverage.
- **Does `wishenka/wishlists/repository.py` importing `wishenka.wishlists.service` need refactoring here?**
  No. `wishenka/wishlists/service.py` does not import `repository` or `store` at runtime (`TYPE_CHECKING` only), so `repository -> service` is not part of a cycle. Keeping `repository.py` untouched avoids unnecessary churn outside `WISHENKA-357` scope.
