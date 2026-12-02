# WISHENKA-419: Technical Debt Analysis

Scope: `git diff` across [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) (`ZaraRule`, `_ZARA_*`, `_BUILTIN_RULES`, `__all__`), [tests/test_temu_support.py](file:///home/src/tests/test_temu_support.py), [tests/test_zara_support.py](file:///home/src/tests/test_zara_support.py), and synthetic cassettes [tests/cassettes/marketplaces/zara_product.yaml](file:///home/src/tests/cassettes/marketplaces/zara_product.yaml) and [tests/cassettes/marketplaces/zara_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/zara_antibot.yaml), evaluated against [10-requirements.md](file:///home/src/ai-tasks/WISHENKA-419/10-requirements.md), [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-419/20-architecture.md) (including accepted risks 1–4), [40-code-cleanup.md](file:///home/src/ai-tasks/WISHENKA-419/40-code-cleanup.md), and [50-observability.md](file:///home/src/ai-tasks/WISHENKA-419/50-observability.md).

Severity & Blocker Classification:
- **Blocker**: Broken, incomplete, or unsafe relative to Definition of Done, or missing explicit `pytest.mark.timeout` markers (`do-testing`). Must be resolved before closing the task.
- **High** (`NON-BLOCKER`): Unverified runtime assumptions against live external behavior (e.g., synthetic-only cassettes, unverified live HTML/JSON-LD markup, URL/`v1`/`v2`/variant schemas, or short-link redirects) that could cause false negatives or degraded previews in production.
- **Medium** (`NON-BLOCKER`): Partial coverage of edge cases or fallback/challenge detection where safe degradation exists (e.g., 200 OK anti-bot pages without generic signatures).
- **Low** (`NON-BLOCKER`): Code-sharing/cleanup opportunities, minor test-coverage gaps already covered at base-class level, or out-of-scope future enhancements (e.g., regional domains).

## Blocker Review

No Step 7 **Blocker** found:
- **DoD 1 (Recognition & URL normalization)**: Met. `ZaraRule` matches only `zara.com` and `www.zara.com` without ports or credentials (`exact_domain_match=True`, `allowed_hosts=_ZARA_HOSTS`), recognizes `/es/<lang>/<slug>-p<id>.html` and `/es/<lang>/p<id>.html` (`_ZARA_ES_LANGS = {"es", "en", "ca", "gl", "eu"}`, 6–12 digit `<id>`, rejecting trailing slashes) via `_ZARA_PRODUCT_RE`, preserves allowlisted variant keys (`_ZARA_VARIANT_KEYS`) in canonical `variant_keys` order via `BaseMarketplaceRule._filter_variant_params`, strips `v2` and tracking/noise parameters, normalizes to `https://www.zara.com/es/<lang>/<segment>`, and is idempotent. Non-product, out-of-region (`/fr/fr/...`, `/us/en/...`), and unsafe URLs return `product_identity=None` and degrade with `not_a_product_link` without network calls.
- **DoD 2–3 (Data extraction, Spanish EUR pricing & variants)**: Met. `store_name_overrides_page=True` and `strict_pricing=True` preserve `store_name="Zara"`, parse Spanish EUR price formats (`29,95 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `29,95 EUR`, `EUR 29,95`), and drop both price and currency when currency is missing/unrecognized or offers are ambiguous (`AggregateOffer` range, multiple `Offer`s). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (pre-existing shared behavior tracked in `WISHENKA-459`).
- **DoD 4–5 (Resilience & safety)**: Met. `fetcher.py`, `ssrf.py`, `service.py`, `parser.py`, `schemas.py`, `models.py`, and `rules_config.py` are untouched; SSRF checks, size/timeout limits, caching, external short-link redirect handling (`go.zara`), redirect identity checks (`redirected_off_product`), and anti-bot degradation (`anti_bot_challenge`) apply unchanged.
- **DoD 6 (Compatibility)**: Met. `ZaraRule` is appended last in `_BUILTIN_RULES` (after `IkeaRule`) and exported in `__all__`; [tests/test_temu_support.py](file:///home/src/tests/test_temu_support.py) was updated for `_BUILTIN_RULES` order, [40-code-cleanup.md](file:///home/src/ai-tasks/WISHENKA-419/40-code-cleanup.md) records `make analyze` clean (`0` issues in `346` files) and `491 passed in 0.69s` across `test_zara_support.py`, `test_temu_support.py`, and `test_marketplace_cassettes.py`, and [50-observability.md](file:///home/src/ai-tasks/WISHENKA-419/50-observability.md) records `70 passed in 0.21s` for `test_zara_support.py`.
- **Test Timeouts (`do-testing`)**: Met. [tests/test_zara_support.py](file:///home/src/tests/test_zara_support.py) declares module-level `pytestmark = pytest.mark.timeout(15)` and uses an offline per-host DNS stub (`_offline_dns`).
- **DoD 6 (Docs)**: `doc/dev/items.md` does not yet document Zara (`zara.com/es`) support or the updated cassette count (`28 -> 30`). This is the planned work of **Step 8** (`td-70-dev-docs`) and must be completed before closing `WISHENKA-419`.

## Shortcuts Taken

### TD-1 Unverified live `zara.com/es` HTTP responses, `go.zara` / `zara.com/share/` short-link redirects, HTML/JSON-LD markup, and `v1`/`v2`/variant query params (Severity: High) — NON-BLOCKER (NEW)
- **Context**: Accepted risks 2–4 in [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-419/20-architecture.md). Because `zara.com` uses WAF/anti-bot protection (e.g., Akamai) and bypassing CAPTCHA/anti-bot is prohibited, [tests/cassettes/marketplaces/zara_product.yaml](file:///home/src/tests/cassettes/marketplaces/zara_product.yaml) and [tests/cassettes/marketplaces/zara_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/zara_antibot.yaml) are synthetic hand-written fixtures, not live captures.
- **Impact**:
  - Product path rules (`/es/<lang>/<slug>-p<id>.html` and `/es/<lang>/p<id>.html` without trailing slash, `<lang>` in `{"es", "en", "ca", "gl", "eu"}`, 6–12 digit ID), `_ZARA_VARIANT_KEYS` (`v1`, `variant`, `color`, `colour`, `size`, `talla`, `sku`, `sku_id`), stripping of `v2`, and `_ZARA_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`) are based on web research rather than live responses.
  - Any unlisted variant query key, variant value outside `[A-Za-z0-9_. -]{1,64}` (e.g., `+` or `%`-encoded characters), alternate product path format (or trailing slash), or `v2` affecting live price/variant rendering degrades safely by stripping `v2`/unlisted keys or returning `not_a_product_link`.
  - External short links (`go.zara/...`) rely on HTTP 30x redirects in `service.py` + `fetcher.py`; if `go.zara` uses an intermediate JS/HTML landing page instead of HTTP 30x, or if share links use `https://www.zara.com/share/...` (same `zara.com` host without `/es/...-p<id>.html`), `ZaraRule` (`requires_product_url=True`) rejects `zara.com/share/...` as `not_a_product_link` without a network request.
  - `require_bound_offer` is left `False` so OpenGraph/Microdata and query-parameterized variant URLs (`v1`, `color`, `size`) are not rejected, relying on `strict_pricing=True`. If live pages lack static structured data, render variant prices only via client-side JS, or use custom HTML markup, preview degrades to manual price/currency entry.
- **Remediation**: Perform a manual, non-circumventing check of live `zara.com/es` / `www.zara.com/es` HTTP responses, `go.zara` and `zara.com/share/` short-link redirect behavior, product URLs, `v1`/`v2`/variant query keys and value formats, and HTML/JSON-LD markup; capture real responses into cassettes (`WISHENKA-445` pattern) and adjust `ZaraRule` / `_ZARA_*` constants if needed.

### TD-2 No Zara-specific anti-bot signatures in `CHALLENGE_SIGNATURES` (Severity: Medium) — NON-BLOCKER (existing `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456`)
- **Context**: Accepted risk 4 in [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-419/20-architecture.md). `CHALLENGE_SIGNATURES` in `wishenka/items/service.py` was left unchanged.
- **Impact**: HTTP 403/429/503 responses and existing generic signatures (`cloudflare`, `turnstile`, `access denied`, etc.) trigger `anti_bot_challenge`, but an HTTP 200 OK Akamai/WAF challenge page without known generic tokens or an off-product redirect would be parsed as a normal page (potentially yielding a junk `<title>` with empty `price`/`currency` under `strict_pricing=True`).
- **Remediation**: Covered by existing shared challenge-handling and real-response capture debt (`WISHENKA-444`, `WISHENKA-445`, `WISHENKA-455`, `WISHENKA-456`; no duplicate ticket needed).

## Code Quality Issues

### TD-3 Pre-existing shared marketplace debt across rules (Severity: Low) — NON-BLOCKER (existing `WISHENKA-457` / `WISHENKA-458` / `WISHENKA-459` / `WISHENKA-462`)
- **Location**: `wishenka/items/marketplaces.py` (`_parse_safe_path_url`, `ZaraRule`, other marketplace rules), `wishenka/items/service.py`, `wishenka/items/parser.py`.
- **Details**:
  - `ZaraRule`, `IkeaRule`, `DecathlonRule`, `MediaMarktRule`, `PcComponentesRule`, and `ElCorteInglesRule` share `_parse_safe_path_url` and `BaseMarketplaceRule._filter_variant_params` in `wishenka/items/marketplaces.py`, while `AliExpressRule`, `AmazonEsRule`, `TemuRule`, and `MiraviaRule` still keep separate input-validation logic (`WISHENKA-462`).
  - Pre-existing shared marketplace debt applies unchanged: off-list redirects download the response body before `product_identity` discards it (`WISHENKA-457`), strict pricing remains opt-in per rule (`WISHENKA-458`), and degraded DTOs still default `currency` to `DEFAULT_CURRENCY` (`RUB`) (`WISHENKA-459`).

### TD-4 Regional Zara domains, `m.zara.com`, `static.zara.net`, and non-`/es/<lang>/` storefronts excluded by scope (Severity: Low) — NON-BLOCKER (by design / future extension)
- **Context**: `ZaraRule` restricts `allowed_hosts` to `zara.com` and `www.zara.com` (`exact_domain_match=True`) and path prefix `/es/<lang>/` (`_ZARA_ES_LANGS`), matching [10-requirements.md](file:///home/src/ai-tasks/WISHENKA-419/10-requirements.md) scope.
- **Impact**: Links from `m.zara.com`, `static.zara.net`, or other country storefronts (`/fr/fr/...`, `/us/en/...`, `/uk/en/...`, `zara.fr`, `zara.co.uk`) fall back to generic preview parsing without `ZaraRule` normalization. Not a defect for `WISHENKA-419`, recorded only as a potential future extension if multi-country Zara support is requested.

## Missing Tests

- **Live `zara.com/es` and `go.zara` / `zara.com/share/` response verification**: Only synthetic cassettes (`zara_product.yaml`, `zara_antibot.yaml`) exist; live HTTP responses, `go.zara` and `zara.com/share/` redirect chains, HTML/JSON-LD markup, and `v1`/`v2`/variant query keys are untested in CI (tracked in TD-1).
- **Duplicate variant parameter deduplication**: `ZaraRule._filter_variants` passes `dedup_as_removed=True` to `_filter_variant_params`; duplicate-key deduplication is tested on `BaseMarketplaceRule` (`test_wishenka_465_shared_helpers_repro.py`) rather than via a dedicated case in [tests/test_zara_support.py](file:///home/src/tests/test_zara_support.py) (Severity: Low).

## Performance Concerns

- No new performance regressions: `_parse_safe_path_url` bounds input length (`<= 4096`) and `ZaraRule._identify` uses linear/anchored regexes.
- Pre-existing off-list redirect behavior downloads the target page before `product_identity` rejects it (`WISHENKA-457`).

## Follow-up Tasks

- [x] **Step 8 (in-task, required for DoD 6)**: Update `doc/dev/items.md` with Zara (`zara.com/es`) support, URL normalization, variant allowlist rules (`v1` retained, `v2` stripped), known limitations (unverified live markup/`v1`/`v2`/short-link `go.zara` and `zara.com/share/` behavior, anti-bot fallback), and cassette count (`28 -> 30`).
- [x] **Verify live `zara.com/es` HTTP responses, `go.zara` / `zara.com/share/` short-link redirects, `v1`/`v2`/variant query params, and capture real response fixtures** (Severity: High) — check live `zara.com/es` / `www.zara.com/es` product URLs, `go.zara` and `zara.com/share/` redirect behavior, `v1`/`v2` and variant query keys/value alphabets, and structured-data/anti-bot HTML without bypassing anti-bot; capture real responses into cassettes and update `ZaraRule` if needed (TD-1) -> [WISHENKA-479](https://pypost.atlassian.net/browse/WISHENKA-479).
- `NON-BLOCKER — existing`: Reuse `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456` (real challenge captures & anti-bot/junk-title handling), `WISHENKA-457` (off-list redirect body download), `WISHENKA-458` (strict pricing across stores), `WISHENKA-459` (degraded DTO `DEFAULT_CURRENCY` default), `WISHENKA-462` (input-validation alignment).
