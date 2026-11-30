# WISHENKA-322: Observability Implementation

## Logging Implementation

### Added Logs

- **WARNING**: `wishenka/web/routes/wishlists.py` (`create_wishlist`) - `wishlist_idempotency_conflict` when an `Idempotency-Key` is reused with a different request payload or actor mismatch (`IdempotencyConflictError`), returning HTTP 409. Logs `event`, `reason="idempotency_conflict"`, `operation="create_wishlist"`, and `user_id` without logging the raw `Idempotency-Key` or request payload.
- **WARNING**: `wishenka/web/idempotency.py` (`parse_idempotency_key`, pre-existing shared helper) - `idempotency_key_invalid` when a malformed `Idempotency-Key` header is rejected with HTTP 400. Logs `method`, `route_path`, and `key_length` without logging the raw key.
- **INFO**: `wishenka/web/routes/wishlists.py` (`create_wishlist`) - `idempotency_replay_hit` when a matching active `Idempotency-Key` record is replayed (`created_id is None`). Logs `event`, `operation="create_wishlist"`, `user_id`, and `response_status` after transaction completion, without emitting duplicate `wishlist_created` or `wishlist_mutation_committed` events, and without logging the raw `Idempotency-Key` or response payload.
- **INFO**: `wishenka/web/routes/wishlists.py` (`create_wishlist`, post-commit) - `wishlist_created` and `wishlist_mutation_committed` (`operation="create_wishlist"`) are emitted only after `store.run_repository(work)` commits when `created_id is not None`, preventing post-commit route logs on rollback.

### Log Structure

Log format used:
- Structured logs: yes (`extra` dict formatted via `wishenka.logging.JsonFormatter`)
- Includes context: yes (`event`, `operation`, `user_id`, `wishlist_id` / `response_status` / `reason` as applicable; no PII, user-entered text, tokens, or raw `Idempotency-Key` values)
- Log levels: `INFO`, `WARNING` (syslog-compatible)

## Metrics Implementation (if applicable)

Not applicable: the repository has no Prometheus/OpenTelemetry metrics pipeline; operational monitoring relies on structured JSON logs (`wishenka.logging.JsonFormatter`).

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [x] Log aggregation (structured JSON via `JsonFormatter`)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (verified via `tests/test_wishlist_create_observability.py`, 11 passed, and `tests/test_wishenka_322_repro.py`, 7 passed)
- [x] Metrics are collected correctly (N/A — no metrics subsystem)
- [x] Logging works in error scenarios (verified 409 `wishlist_idempotency_conflict` and rollback suppression in `tests/test_wishenka_322_repro.py`)
- [x] Large data structures are not logged (verified no raw `Idempotency-Key`, payload `name`/`description`, or tokens appear in log records)
- [x] Metrics are available for monitoring (N/A)

## Notes

- `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.create_wishlist`) continues to emit its pre-existing `wishlist_created` service log inside `action`; this was preserved because `tests/test_wishlist_create_observability.py` and `tests/test_wishlist_roles_lifecycle.py` assert its presence. Route-level `wishlist_created` and `wishlist_mutation_committed` logs in `wishenka/web/routes/wishlists.py` are emitted only after `store.run_repository(work)` commits.
- `ai-tasks/WISHENKA-322/00-roadmap.md` has Step 6 marked `[/]` with `ai-tasks/WISHENKA-322/50-observability.md` listed; `[x]` is reserved for the orchestrator after review passes.
