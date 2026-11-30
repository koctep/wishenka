# WISHENKA-184: Observability Implementation

## Logging Implementation

### Added Logs

Existing structured logging in the domain (`RepoWishlistOps` on logger `wishenka.wishlists`), web transport (`wishenka.web.wishlists`), and reminder worker (`wishenka.wishlists.notices`) already covers all paths touched by WISHENKA-184 without exposing sensitive payloads (no titles, descriptions, tokens, or message bodies are logged):

- **EMERG**: None (not applicable)
- **ALERT**: None (not applicable)
- **CRIT**: None (not applicable)
- **ERR**:
  - `wishenka/web/routes/wishlists.py` (`execute`, line 122) — logs `wishlist_store_error` on unexpected `SQLAlchemyError` (non-busy database errors).
- **WARNING**:
  - `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.set_member_role`, line 472) — logs `role_change_denied` with `wishlist_id`, `actor_id`, `target_user_id` when a non-owner attempts a role change or targets the owner.
  - `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.set_member_role`, line 488) — logs `member_not_found` with `wishlist_id`, `target_user_id` when the target member does not exist on the wishlist.
  - `wishenka/web/routes/wishlists.py` (`set_role`, line 862) — logs `role_change_denied` with `wishlist_id`, `actor_id`, `target_user_id` on `PermissionDeniedError` before re-raising to `execute()`.
  - `wishenka/web/routes/wishlists.py` (`execute`, lines 142, 156) — logs `wishlist_permission_denied` and `wishlist_archived_mutation_blocked` with `operation`.
- **NOTICE**: None (Python `logging` uses standard levels; significant domain events are recorded via `record_shared_event` and `INFO` structured logs).
- **INFO**:
  - `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.update_wishlist`, line 449) — logs `wishlist_updated` with `wishlist_id`, `user_id` (actor `telegram_id`), and records `"list_updated"` via `record_shared_event` when fields actually changed.
  - `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.set_member_role`, line 503) — logs `member_role_updated` with `wishlist_id`, `target_user_id`, `new_role`, `actor_id`, and records `"membership_changed"` via `record_shared_event` when the role changed.
  - `wishenka/web/routes/wishlists.py` (`update_wishlist`, line 478; `set_role`, line 875; `execute`, line 113) — logs `wishlist_updated`, `member_role_updated`, and `wishlist_mutation_committed` (`operation="update_wishlist"`).
- **DEBUG**:
  - `wishenka/notices/reminders.py` (`claim_reminder`, line 367) — logs `service_notice_skipped` with `outbox_id`, `kind`, `reason="ineligible"` whenever `_resolve_live_reminder_content(conn, row)` returns `None` or delivery prerequisites fail.

### Log Structure

Log format used:
- Structured logs: **yes** (`extra={"event": ..., ...}` fields alongside parameterized message strings)
- Includes context: **yes** (`wishlist_id`, `user_id` / `actor_id`, `target_user_id`, `new_role`, `operation`, `outbox_id`, `kind`, `reason`)
- Log levels: `ERROR`, `WARNING`, `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

### Performance Metrics

Not applicable — the repository does not expose Prometheus or runtime performance metrics; this task only refactors reminder live-eligibility resolution and wishlist mutation ownership.

### Business Metrics

Domain audit/notification events emitted via `RepoWishlistOps.record_shared_event(...)`:
- `"list_updated"` — emitted in `RepoWishlistOps.update_wishlist` (`wishenka/wishlists/repo_ops.py:448`) when wishlist metadata changes.
- `"membership_changed"` — emitted in `RepoWishlistOps.set_member_role` (`wishenka/wishlists/repo_ops.py:501`) when a member's role changes.

### System Health Metrics

Not applicable — no new system health metrics added.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A for this codebase)
- [ ] Grafana dashboards (N/A for this codebase)
- [ ] Alerting rules (N/A for this codebase)
- [x] Log aggregation (structured `extra` fields on `wishenka.wishlists`, `wishenka.web.wishlists`, and `wishenka.wishlists.notices` loggers)

## Validation Results

Validation results:
- [x] Logs are correctly formatted — verified by `tests/test_wishlist_management_observability.py` and `tests/test_wishenka_184_repro.py` (`13 passed in 1.48s` via `.venv/bin/pytest tests/test_wishenka_184_repro.py tests/test_wishlist_management_observability.py`)
- [ ] Metrics are collected correctly (N/A — no Prometheus metrics in project; shared domain events verified by `test_wishenka_184_repro.py`)
- [x] Logging works in error scenarios — `role_change_denied`, `member_not_found`, `wishlist_permission_denied`, `wishlist_archived_mutation_blocked`, and `service_notice_skipped` verified
- [x] Large data structures are not logged — only scalar IDs, roles, event names, and operation names are logged; no wishlist titles, descriptions, or reminder bodies appear in log payloads
- [ ] Metrics are available for monitoring (N/A)

## Notes

- No new log statements were required in production code because `RepoWishlistOps`, `wishenka.web.routes.wishlists`, and `wishenka.notices.reminders` already emit the expected structured events (`wishlist_updated`, `role_change_denied`, `member_not_found`, `member_role_updated`, `service_notice_skipped`) and `record_shared_event` calls without leaking sensitive fields.
- Note for future cleanup/observability: `update_wishlist` and `set_role` in `wishenka/web/routes/wishlists.py` still emit `wishlist_updated`, `role_change_denied`, and `member_role_updated` alongside `RepoWishlistOps`, so HTTP-triggered mutations emit both domain and transport log records; this preserves existing `test_wishlist_management_observability.py` contracts.
