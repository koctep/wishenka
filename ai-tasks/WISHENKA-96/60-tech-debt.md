# WISHENKA-96: Technical Debt Analysis

## Shortcuts Taken

1. **Process-global `MarketplaceRegistry` singleton**:
   - `wishenka/items/marketplaces.py` stores `_default_manager` as a module-level singleton, and `create_app` lifespan (`wishenka/web/app.py`) calls `MarketplaceRegistry.configure(...)` on startup and `MarketplaceRegistry.reset_to_defaults()` on shutdown.
   - If multiple FastAPI app instances coexist in one process (e.g., in parallel tests or multi-app hosting), they share and overwrite the same global rules state.
2. **Unthrottled `stat()` error logging when a configured file is deleted**:
   - `MarketplaceRulesManager.reload_if_changed()` (`wishenka/items/rules_config.py`) deduplicates repeated parse/validation errors via `_last_failed_stat`, but if the rules file is deleted after startup, `self._path.stat()` raises `OSError` and logs `marketplace_rules_reload_failed` on every polling tick (`interval_seconds`).
3. **First-match ordering without overlap detection or URL scheme validation**:
   - `MarketplaceRuleConfig.icon_url` (`wishenka/items/rules_config.py`) strips whitespace but does not validate URL schemes (`http`/`https`/relative path).
   - Overlapping domains across multiple `MarketplaceRuleConfig` entries are resolved purely by list order with no validation warning or longest-domain specificity.
4. **Untyped PyYAML import**:
   - `wishenka/items/rules_config.py` uses `# type: ignore[import-untyped]` for `import yaml` (consistent with `wishenka/items/cassettes.py`) because `types-PyYAML` is not installed in dev dependencies.

## Code Quality Issues

1. **`Any` annotations in `wishenka/items/rules_config.py`**:
   - `_stat_signature(stat_result: Any)` can be typed as `os.stat_result`.
   - `MarketplaceRulesSnapshot.rules` (`tuple[Any, ...]`), `MarketplaceRulesManager._rule_factory` (`Callable[[MarketplaceRuleConfig], Any]`), and `_extra_rules` (`list[Any]`) use `Any` to avoid a circular import with `wishenka/items/marketplaces.py`; defining a lightweight `Protocol` in `rules_config.py` (or `TYPE_CHECKING` import) would eliminate `Any`.
2. **Redundant `isinstance` check in `wishenka/items/marketplaces.py`**:
   - `MarketplaceRegistry.get_rule` checks `isinstance(rule, (BaseMarketplaceRule, MarketplaceRule))`, where `BaseMarketplaceRule` already satisfies the `@runtime_checkable` `MarketplaceRule` protocol.

## Missing Tests

All 12 tests in `tests/test_marketplace_rules_config.py` have explicit timeout markers (`pytestmark = pytest.mark.timeout(10)`). The following edge cases are not yet covered by automated tests:

1. **File deletion after valid load**: verifying that deleting the rules file during runtime preserves the last valid snapshot rather than crashing or resetting to defaults.
2. **Recovery after failed reload**: valid config -> invalid config (error logged, previous rules kept) -> corrected valid config (new rules applied).
3. **Malformed root / empty file / non-UTF-8 bytes**: empty file, YAML list/scalar root, unknown keys (`extra="forbid"`), and `UnicodeDecodeError`.
4. **Partial config defaults**: omitting `tracking` or `marketplaces` in YAML/JSON and verifying Pydantic defaults apply as designed.

## Performance Concerns

- **Linear rule scan in `MarketplaceRegistry.get_rule`**: `get_rule` iterates `snapshot.rules` and each rule's `domains` tuple linearly on every lookup. This is negligible for the expected scale (5–50 marketplaces), while `snapshot.tracking_keys` is already a `frozenset[str]` for O(1) lookup. If the registry grows to hundreds of marketplaces, indexing exact domains in a `dict[str, MarketplaceRule]` inside `MarketplaceRulesSnapshot` would make exact-domain lookups O(1).
- `load_rules_config_from_file` reads the entire config file via `path.read_text()` without a file-size cap (acceptable for operator-managed config files, but worth bounding if untrusted inputs are ever supported).

## Follow-up Tasks

- **TECH-DEBT (Low)**: Deduplicate repeated `stat()` `OSError` log events in `MarketplaceRulesManager.reload_if_changed()` when a configured rules file is missing/deleted, and add a `Protocol` in `wishenka/items/rules_config.py` to replace `Any` on `rules` / `rule_factory` — Jira: [WISHENKA-381](https://pypost.atlassian.net/browse/WISHENKA-381).
- **TECH-DEBT (Low)**: Add edge-case tests in `tests/test_marketplace_rules_config.py` for post-load file deletion, invalid-to-valid reload recovery, empty/non-mapping/non-UTF-8 files, and partial-config defaults — Jira: [WISHENKA-380](https://pypost.atlassian.net/browse/WISHENKA-380).
- **TECH-DEBT (Low)**: Validate `MarketplaceRuleConfig.icon_url` scheme (`http`/`https` or relative path) and consider injecting `MarketplaceRulesManager` via `app.state` if multi-app isolation is needed — Jira: [WISHENKA-382](https://pypost.atlassian.net/browse/WISHENKA-382).
- `NON-BLOCKER — pre-existing`: `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows` and `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging` fail in `make test` (`reminder_outbox` / `notice_outbox_purged` retention) — tracked in Jira as `WISHENKA-372`.
