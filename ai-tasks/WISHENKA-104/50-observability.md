# WISHENKA-104: Observability Implementation

## Logging Implementation

### Existing Logs (Sufficient — No New Logs Added)

No additional logging was required for WISHENKA-104 because all affected server-side routes already emit structured logs and all client-side enhancements are intentionally non-intrusive:

- **INFO** (`wishenka/web/routes/items_ui.py`):
  - `quick_add_item` (`ui_item_quick_add_success`), `submit_new_item` (`ui_item_create_success`), `submit_edit_item` (`ui_item_edit_saved`), `archive_item_ui` (`ui_item_archived`), and `restore_item_ui` (`ui_item_restored`) already log structured operational events with `wishlist_id`, `item_id`, `actor_id`, `user_id`, and operation-specific metadata.
- **WARNING** (`wishenka/web/routes/items_ui.py`):
  - `quick_add_item` (`ui_item_quick_add_validation_error`) and `_modal_domain_error_response` (`ui_modal_domain_error`) already log validation and domain errors with `operation`, `error_type`, `status_code`, `wishlist_id`, `item_id`, `actor_id`, and `user_id`.
- **ERR** (FastAPI / ASGI exception handling):
  - `_render_item_oob_resets()` (`wishenka/web/routes/items_ui.py`) validates `if reset_quick_add and wishlist_id is None: raise ValueError(...)` and delegates directly to `templates.get_template("partials/item_oob_resets.html").render(...)`. Any template rendering or missing-argument failure propagates to FastAPI's error handler without being swallowed.
  - Logging per-call inside `_render_item_oob_resets()` or dumping rendered OOB HTML fragments would add redundant noise and violate the rule against logging large data structures.
- **Client-side (`wishenka/web/static/app.js`)**:
  - `triggerHaptic(kind)` intentionally degrades silently (no-op when `window.Telegram.WebApp` / `HapticFeedback` is unavailable or `isVersionAtLeast('6.1')` is false, plus `try/catch` around SDK calls) so standard browsers and older WebViews do not emit console noise.
  - `trackQuickAddViewport()` intentionally degrades silently when `#quick-add-bar` or `window.visualViewport` is absent, and resets `--quick-add-keyboard-offset` to `0px` in `catch` if viewport geometry throws.

### Log Structure

Log format used in `wishenka/web/routes/items_ui.py` (`logger = logging.getLogger("wishenka.web.items_ui")`):
- Structured logs: yes (`extra={...}` with `event`, `wishlist_id`, `item_id`, `actor_id`, `user_id`)
- Includes context: yes (identifiers and status/outcome fields only, no HTML payloads)
- Log levels: `INFO`, `WARNING` (plus FastAPI/ASGI `ERROR` on unhandled exceptions)

## Metrics Implementation (if applicable)

N/A — WISHENKA-104 refactors OOB HTML rendering into Jinja2 partials and adds client-side `HapticFeedback` and `visualViewport` CSS variable updates. No new endpoints, background jobs, or metric backends are introduced in this task.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A for this task)
- [ ] Grafana dashboards (N/A for this task)
- [ ] Alerting rules (N/A for this task)
- [ ] Log aggregation (ELK, Loki, etc.) (existing structured `wishenka.web.items_ui` logs remain compatible)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (verified existing structured `logger.info` / `logger.warning` calls in `wishenka/web/routes/items_ui.py`)
- [x] Metrics are collected correctly (N/A — no new metrics added)
- [x] Logging works in error scenarios (existing validation/domain error logging and FastAPI exception propagation preserved)
- [x] Large data structures are not logged (rendered OOB HTML is never logged)
- [x] Targeted tests pass (`.venv/bin/pytest tests/test_wishenka_104_csp_oob_repro.py`: 5 passed)

## Notes

- Neither `wishenka/web/routes/items_ui.py` nor `wishenka/web/static/app.js` required code edits in Step 6.
- `ai-tasks/WISHENKA-104/00-roadmap.md` has STEP 6 marked `[/]` pending orchestrator review.
