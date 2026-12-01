# WISHENKA-286: Observability Implementation

## Logging Implementation

### Added Logs

Step 6 changes no code. The logging this task needs was added in Step 4 and was reviewed here.

- **WARNING**: `items/service.py`, `fetch_preview` - `item_preview_invalid_url`: the link cannot
  be cleaned safely, or it was cut inside its credentials. Fields: `input_type`, `duration_ms`,
  `fallback_reason="invalid_url"`. No link, domain, residual text or exception text.

Changed in Step 4:

- `input_classified` (`DEBUG`): `url_domain` is the host only, and `None` for a truncated link.
- `marketplace_url_cleaned` (`INFO`): `url_domain` no longer falls back to `netloc`.
- `marketplace_rule_matched` (`DEBUG`): a raw link is no longer used as the domain.
- `fetch_and_extract_fallback` (`WARNING`): sanitized `url`; for an uncleanable link,
  `[invalid-url]` and the exception class name instead of its text.
- `ui_item_quick_add_preview` (`INFO`): `domain` comes only from the sanitized `preview.url`.

No other levels (EMERG, ALERT, CRIT, ERR, NOTICE) are needed: a rejected link is handled user
input, not a service failure.

### Decisions: Not Added

- `url_truncated` is not a field of `item_preview_invalid_url`. The approved architecture limits
  the event to `input_type`, `duration_ms` and `fallback_reason`. As a result, an operator cannot
  tell a truncated link from another uncleanable one, or count the known false positives of the
  truncation rule separately. A boolean would carry no user data if the owner wants it later.
- No log in `sanitize_link`, `extract_domain` or the truncation rule: they are pure helpers, and
  the rejection is logged once by the caller.
- No log in `get_rule` when the domain is undetermined: a normal "no rule" result.
- No `exc_info` on the changed paths: a traceback can quote part of a password.

### Log Structure

- Structured logs: yes (`extra` fields, `JsonFormatter` and `TextFormatter`).
- Includes context: yes (event, input type, duration, fallback reason).
- Log levels: `DEBUG`, `INFO`, `WARNING`.

## Metrics Implementation (if applicable)

Not applicable: the repository has no metrics system, and this task does not justify adding one.
The rejection count and duration can be derived from `item_preview_invalid_url` records
(`duration_ms`).

## Monitoring Integration

- [ ] Prometheus metrics (not applicable)
- [ ] Grafana dashboards (not applicable)
- [ ] Alerting rules (not applicable)
- [ ] Log aggregation (nothing task-specific to configure)

## Validation Results

- [x] Logs are correctly formatted: `item_preview_invalid_url` and `item_preview_ssrf_blocked`
  were rendered with both formatters by a temporary offline probe; no fake credential markers in
  the output.
- [ ] Metrics are collected correctly (no metrics)
- [x] Logging works in error scenarios: `tests/test_url_credentials_domain.py` and
  `tests/test_ssrf_configurable_settings.py`, 165 passed.
- [x] Large data structures are not logged.
- [ ] Metrics are available for monitoring (no metrics)
- Access log: the details form sends `raw_input` in a `GET` query string. The `uvicorn.access`
  filter (`ShareTokenAccessFilter`, `sanitize_log_path`) drops the query string; checked with a
  synthetic record. `RequestLoggingMiddleware` logs the path through the same function. A reverse
  proxy in front of the service was not checked.

## Notes

- Formally valid forms listed under the residual limitations in `20-architecture.md` (for example
  `https://u:12/w@host`) are treated as ordinary links, so logs can still contain the name as the
  domain, and records that quote the link can contain the rest.
- `item_preview_network_error` and `item_metadata_parsing_error` still log exception text. They
  are reached only after the link passed `sanitize_link`; this step did not audit what exception
  text can quote from query strings or redirect targets.
- Step 8: add `item_preview_invalid_url` to the event table in `doc/dev/items.md`.
