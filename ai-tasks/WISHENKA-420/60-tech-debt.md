# WISHENKA-420: Technical Debt Analysis

Scope: `git diff` across [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) (`ZalandoRule`, `_ZALANDO_*`, `_BUILTIN_RULES`, `__all__`), [tests/test_temu_support.py](file:///home/src/tests/test_temu_support.py), [tests/test_zalando_support.py](file:///home/src/tests/test_zalando_support.py), and synthetic cassettes [tests/cassettes/marketplaces/zalando_product.yaml](file:///home/src/tests/cassettes/marketplaces/zalando_product.yaml) and [tests/cassettes/marketplaces/zalando_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/zalando_antibot.yaml), evaluated against [10-requirements.md](file:///home/src/ai-tasks/WISHENKA-420/10-requirements.md), [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-420/20-architecture.md) (including accepted risks 1–4), [40-code-cleanup.md](file:///home/src/ai-tasks/WISHENKA-420/40-code-cleanup.md), and [50-observability.md](file:///home/src/ai-tasks/WISHENKA-420/50-observability.md).

Severity & Blocker Classification:
- **Blocker**: Broken, incomplete, or unsafe relative to Definition of Done, or missing explicit `pytest.mark.timeout` markers (`do-testing`). Must be resolved before closing the task.
- **High** (`NON-BLOCKER`): Unverified runtime assumptions against live external behavior (e.g., synthetic-only cassettes, unverified live HTML/JSON-LD markup, URL/variant/offer schemas, or short-link redirects) that could cause false negatives or degraded previews in production.
- **Medium** (`NON-BLOCKER`): Partial coverage of edge cases or fallback/challenge detection where safe degradation exists (e.g., 200 OK anti-bot pages without generic signatures).
- **Low** (`NON-BLOCKER`): Code-sharing/cleanup opportunities, minor test-coverage gaps already covered at base-class level, or out-of-scope future enhancements (e.g., regional domains).

## Blocker Review

No Step 7 **Blocker** found:
- **DoD 1 (Recognition & URL normalization)**: Met. `ZalandoRule` matches only `zalando.es` and `www.zalando.es` without ports or credentials (`exact_domain_match=True`, `allowed_hosts=_ZALANDO_HOSTS`), recognizes single-segment `/<slug>-<sku>.html` and `/<sku>.html` paths without trailing slashes (`_ZALANDO_PRODUCT_RE` requiring digits in both `<config>` and `<color>` parts of `<sku>`), preserves allowlisted variant/offer keys (`_ZALANDO_VARIANT_KEYS`) in canonical declaration order via `BaseMarketplaceRule._filter_variant_params`, strips tracking/noise parameters, normalizes to `https://www.zalando.es/<segment>`, and is idempotent. Non-product, out-of-region (`zalando.de`, `zalando.fr`, `zalando.co.uk`, `zalando.it`), subdomain (`m.zalando.es`, `static.ztat.net`), and unsafe URLs return `product_identity=None` and degrade with `not_a_product_link` without network calls.
- **DoD 2–3 (Data extraction, Spanish EUR pricing & variants)**: Met. `store_name_overrides_page=True` and `strict_pricing=True` preserve `store_name="Zalando"`, parse Spanish EUR price formats (`79,95 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `79,95 EUR`, `EUR 79,95`), and drop both price and currency when currency is missing/unrecognized or offers are ambiguous (`AggregateOffer` range, multiple `Offer`s). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (pre-existing shared behavior tracked in `WISHENKA-459`).
- **DoD 4–5 (Resilience & safety)**: Met. `fetcher.py`, `ssrf.py`, `service.py`, `parser.py`, `schemas.py`, `models.py`, and `rules_config.py` are untouched; SSRF checks, size/timeout limits, caching, external short-link redirect handling (`zln.do`), redirect identity checks (`redirected_off_product`), and anti-bot degradation (`anti_bot_challenge`) apply unchanged.
- **DoD 6 (Compatibility)**: Met. `ZalandoRule` is appended last in `_BUILTIN_RULES` (after `ZaraRule`) and exported in `__all__`; [tests/test_temu_support.py](file:///home/src/tests/test_temu_support.py) was updated for `_BUILTIN_RULES` order, [40-code-cleanup.md](file:///home/src/ai-tasks/WISHENKA-420/40-code-cleanup.md) records `make analyze` clean (`0` issues in `347` files) and `491 passed in 0.67s` across `test_zalando_support.py`, `test_temu_support.py`, and `test_marketplace_cassettes.py`, and [50-observability.md](file:///home/src/ai-tasks/WISHENKA-420/50-observability.md) records `70 passed in 0.22s` for `test_zalando_support.py`.
- **Test Timeouts (`do-testing`)**: Met. [tests/test_zalando_support.py](file:///home/src/tests/test_zalando_support.py) declares module-level `pytestmark = pytest.mark.timeout(15)` and uses an offline per-host DNS stub (`_offline_dns`).
- **DoD 6 (Docs)**: `doc/dev/items.md` does not yet document Zalando (`zalando.es`) support or the updated cassette count (`30 -> 32`). This is the planned work of **Step 8** (`td-70-dev-docs`) and must be completed before closing `WISHENKA-420`.

## Shortcuts Taken

### TD-1 Unverified live `zalando.es` HTTP responses, `zln.do` short-link redirects, HTML/JSON-LD markup, and variant/size/offer query params (Severity: High) — NON-BLOCKER (NEW)
- **Context**: Accepted risks 2–4 in [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-420/20-architecture.md). Because `zalando.es` may apply WAF/anti-bot protection and bypassing CAPTCHA/anti-bot is prohibited, [tests/cassettes/marketplaces/zalando_product.yaml](file:///home/src/tests/cassettes/marketplaces/zalando_product.yaml) and [tests/cassettes/marketplaces/zalando_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/zalando_antibot.yaml) are synthetic hand-written fixtures, not live captures.
- **Impact**:
  - Product path rules (`/<slug>-<sku>.html` or `/<sku>.html` without trailing slash, `<config>` 6–12 alphanumerics with at least one digit, `<color>` 2–4 alphanumerics with at least one digit), `_ZALANDO_VARIANT_KEYS` (`size`, `talla`, `color`, `colour`, `variant`, `sku`, `offer`, `offer_id`), and `_ZALANDO_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`) are based on web research rather than live responses.
  - Any unlisted variant/size/offer query key, variant value outside `[A-Za-z0-9_. -]{1,64}` (e.g., `+` or `%`-encoded characters), or alternate product path format (such as multi-segment paths, trailing slashes, or non-digit color codes) degrades safely by stripping unlisted keys or returning `not_a_product_link`.
  - External short links (`zln.do/...`) rely on HTTP 30x redirects in `service.py` + `fetcher.py`; if `zln.do` uses an intermediate JS/HTML landing page or tracking interstitial instead of HTTP 30x redirects, preview degrades safely without a product match.
  - `require_bound_offer` is left `False` so OpenGraph/Microdata and query-parameterized variant URLs (`size`, `talla`, `offer`, `offer_id`) are not rejected, relying on `strict_pricing=True`. If live pages lack static structured data, render variant/offer prices only via client-side JS, or use custom HTML markup, preview degrades to manual price/currency entry.
- **Remediation**: Perform a manual, non-circumventing check of live `zalando.es` / `www.zalando.es` HTTP responses, `zln.do` short-link redirect behavior, product URLs, variant/size/offer query keys and value formats, and HTML/JSON-LD markup; capture real responses into cassettes (`WISHENKA-445` pattern) and adjust `ZalandoRule` / `_ZALANDO_*` constants if needed.

### TD-2 No Zalando-specific anti-bot signatures in `CHALLENGE_SIGNATURES` (Severity: Medium) — NON-BLOCKER (existing `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456`)
- **Context**: Accepted risk 4 in [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-420/20-architecture.md). `CHALLENGE_SIGNATURES` in `wishenka/items/service.py` was left unchanged.
- **Impact**: HTTP 403/429/503 responses and existing generic signatures (`cloudflare`, `turnstile`, `access denied`, etc.) trigger `anti_bot_challenge`, but an HTTP 200 OK WAF/anti-bot challenge page without known generic tokens or an off-product redirect would be parsed as a normal page (potentially yielding a junk `<title>` with empty `price`/`currency` under `strict_pricing=True`).
- **Remediation**: Covered by existing shared challenge-handling and real-response capture debt (`WISHENKA-444`, `WISHENKA-445`, `WISHENKA-455`, `WISHENKA-456`; no duplicate ticket needed).

## Code Quality Issues

### TD-3 Pre-existing shared marketplace debt across rules (Severity: Low) — NON-BLOCKER (existing `WISHENKA-457` / `WISHENKA-458` / `WISHENKA-459` / `WISHENKA-462`)
- **Location**: `wishenka/items/marketplaces.py` (`_parse_safe_path_url`, `ZalandoRule`, other marketplace rules), `wishenka/items/service.py`, `wishenka/items/parser.py`.
- **Details**:
  - `ZalandoRule`, `ZaraRule`, `IkeaRule`, `DecathlonRule`, `MediaMarktRule`, `PcComponentesRule`, and `ElCorteInglesRule` share `_parse_safe_path_url` and `BaseMarketplaceRule._filter_variant_params` in `wishenka/items/marketplaces.py`, while `AliExpressRule`, `AmazonEsRule`, `TemuRule`, and `MiraviaRule` still keep separate input-validation logic (`WISHENKA-462`).
  - Pre-existing shared marketplace debt applies unchanged: off-list redirects download the response body before `product_identity` discards it (`WISHENKA-457`), strict pricing remains opt-in per rule (`WISHENKA-458`), and degraded DTOs still default `currency` to `DEFAULT_CURRENCY` (`RUB`) (`WISHENKA-459`).

### TD-4 Regional Zalando domains and subdomains excluded by scope (Severity: Low) — NON-BLOCKER (by design / future extension)
- **Context**: `ZalandoRule` restricts `allowed_hosts` to `zalando.es` and `www.zalando.es` (`exact_domain_match=True`), matching [10-requirements.md](file:///home/src/ai-tasks/WISHENKA-420/10-requirements.md) scope.
- **Impact**: Links from `m.zalando.es`, `static.ztat.net`, or other country storefronts (`zalando.de`, `zalando.fr`, `zalando.co.uk`, `zalando.it`) fall back to generic preview parsing without `ZalandoRule` normalization. Not a defect for `WISHENKA-420`, recorded only as a potential future extension if multi-country Zalando support is requested.

## Missing Tests

- **Live `zalando.es` and `zln.do` response verification**: Only synthetic cassettes (`zalando_product.yaml`, `zalando_antibot.yaml`) exist; live HTTP responses, `zln.do` redirect chains, HTML/JSON-LD markup, and variant/size/offer query keys are untested in CI (tracked in TD-1).
- **Duplicate variant parameter deduplication**: `ZalandoRule._filter_variants` passes `dedup_as_removed=True` to `_filter_variant_params`; duplicate-key deduplication is tested on `BaseMarketplaceRule` (`test_wishenka_465_shared_helpers_repro.py`) rather than via a dedicated case in [tests/test_zalando_support.py](file:///home/src/tests/test_zalando_support.py) (Severity: Low).

## Performance Concerns

- No new performance regressions: `_parse_safe_path_url` bounds input length (`<= 4096`) and `ZalandoRule._identify` uses linear/anchored regexes (`fullmatch` with bounded character groups).
- Pre-existing off-list redirect behavior downloads the target page before `product_identity` rejects it (`WISHENKA-457`).

## Follow-up Tasks

- [x] **Step 8 (in-task, required for DoD 6)**: Update `doc/dev/items.md` with Zalando (`zalando.es`) support, URL normalization, variant/offer allowlist rules, known limitations (unverified live markup/variant params/short-link `zln.do` behavior, anti-bot fallback), and cassette count (`30 -> 32`).
- [x] **Verify live `zalando.es` HTTP responses, `zln.do` short-link redirects, variant/size/offer query params, and capture real response fixtures** (Severity: High) — check live `zalando.es` / `www.zalando.es` product URLs, `zln.do` redirect behavior, variant/size/offer query keys/value alphabets, and structured-data/anti-bot HTML without bypassing anti-bot; capture real responses into cassettes and update `ZalandoRule` if needed (TD-1) -> [WISHENKA-480](https://pypost.atlassian.net/browse/WISHENKA-480).
- `NON-BLOCKER — existing`: Reuse `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456` (real challenge captures & anti-bot/junk-title handling), `WISHENKA-457` (off-list redirect body download), `WISHENKA-458` (strict pricing across stores), `WISHENKA-459` (degraded DTO `DEFAULT_CURRENCY` default), `WISHENKA-462` (input-validation alignment).
