# WISHENKA-357: Observability Implementation

## Evaluation Summary

No new production logging or metrics are needed for `WISHENKA-357`.

The production changes are strictly structural/import-order decoupling with no new runtime operations, I/O paths, state transitions, or failure modes:

- `wishenka/auth/dependencies.py`: replaced `_wishlist_store_type()` (lazy runtime import of `WishlistStore`) with `@runtime_checkable class _ReadTransactionStore(Protocol)` for the `isinstance(wishlist_store, _ReadTransactionStore)` check in `_is_session_active`. Runtime behavior for `WishlistStore` and fallback `AsyncEngine` connections is unchanged.
- `wishenka/notices/store.py`: moved `from wishenka.wishlists.store import WishlistStore` under `if TYPE_CHECKING:` (module already uses `from __future__ import annotations`). Runtime behavior of `NoticeStore` is unchanged.

## Logging Implementation

### Added Logs

None — existing structured logging in both modules remains unchanged:
- `wishenka/auth/dependencies.py` (`logger = logging.getLogger("wishenka.auth")`): continues to emit `WARNING` (`auth_failure`, `session_rejected_revoked_or_deleted`) and `DEBUG` (`auth_session_resolved`).
- `wishenka/notices/store.py` (`logger = logging.getLogger("wishenka.wishlists.notices")`, `locale_logger = logging.getLogger("wishenka.notices.store")`): continues to emit `INFO` (`notice_outbox_purged`, `notice_retention_records_purged`) and `DEBUG` (queue state events, `receipt_notice_late_write_ignored`, `notice_locale_resolved`).

### Log Structure

- Structured logs: yes (unchanged, via `extra={...}` on existing loggers)
- Includes context: yes (unchanged)
- Log levels: `WARNING`, `INFO`, `DEBUG` (unchanged)

## Metrics Implementation (if applicable)

Not applicable — no new metrics introduced.

## Monitoring Integration

Not applicable — no new monitoring integrations required.

## Validation Results

- [x] Existing logging in `wishenka/auth/dependencies.py` and `wishenka/notices/store.py` verified unchanged via `git diff`
- [x] No production code changes required for Step 6

## Notes

Import-order / circular-import decoupling (`Protocol` + `TYPE_CHECKING`) has zero runtime observability surface beyond existing module behavior.
