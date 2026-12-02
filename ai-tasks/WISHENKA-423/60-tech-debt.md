# WISHENKA-423: Technical Debt Analysis

Scope: `git diff` across [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) (`LegoRule`, `_LEGO_*`, `_BUILTIN_RULES`, `__all__`), [tests/test_temu_support.py](file:///home/src/tests/test_temu_support.py), [tests/test_lego_support.py](file:///home/src/tests/test_lego_support.py), and synthetic cassettes [tests/cassettes/marketplaces/lego_product.yaml](file:///home/src/tests/cassettes/marketplaces/lego_product.yaml) and [tests/cassettes/marketplaces/lego_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/lego_antibot.yaml), evaluated against [10-requirements.md](file:///home/src/ai-tasks/WISHENKA-423/10-requirements.md), [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-423/20-architecture.md) (including accepted risks 1–4), [40-code-cleanup.md](file:///home/src/ai-tasks/WISHENKA-423/40-code-cleanup.md), and [50-observability.md](file:///home/src/ai-tasks/WISHENKA-423/50-observability.md).

Severity & Blocker Classification:
- **Blocker**: Broken, incomplete, or unsafe relative to Definition of Done, or missing explicit `pytest.mark.timeout` markers (`do-testing`). Must be resolved before closing the task.
- **High** (`NON-BLOCKER`): Unverified runtime assumptions against live external behavior (e.g., synthetic-only cassettes, unverified live HTML/JSON-LD markup, URL/variant/set schemas, or short-link redirects) that could cause false negatives or degraded previews in production.
- **Medium** (`NON-BLOCKER`): Partial coverage of edge cases or fallback/challenge detection where safe degradation exists (e.g., 200 OK anti-bot pages without generic signatures).
- **Low** (`NON-BLOCKER`): Code-sharing/cleanup opportunities, minor test-coverage gaps already covered at base-class level, or out-of-scope future enhancements (e.g., regional domains/locales).

## Blocker Review

No Step 7 **Blocker** found:
- **DoD 1 (Recognition & URL normalization)**: Met. `LegoRule` matches only `lego.com` and `www.lego.com` without ports or credentials (`exact_domain_match=True`, `allowed_hosts=_LEGO_HOSTS`), recognizes three-segment `/es-es/product/<slug>-<set-number>` and `/es-es/product/<set-number>` paths (`_LEGO_PRODUCT_RE` requiring 4–8 alphanumeric characters with at least one digit), preserves allowlisted variant/offer keys (`_LEGO_VARIANT_KEYS`) in canonical declaration order via `BaseMarketplaceRule._filter_variant_params`, strips tracking/noise parameters and fragments, normalizes to `https://www.lego.com/es-es/product/...`, and is idempotent. Non-product, out-of-region (`/en-us/product/...`, `/de-de/product/...`), subdomain (`shop.lego.com`, `ideas.lego.com`, `education.lego.com`), and unsafe URLs return `product_identity=None` and degrade with `not_a_product_link` without network calls.
- **DoD 2–3 (Data extraction, Spanish EUR pricing & set number)**: Met. `store_name_overrides_page=True` and `strict_pricing=True` preserve `store_name="LEGO"`, parse Spanish EUR price formats (`499,99 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `499,99 EUR`, `EUR 499,99`), preserve `lego:<set_number>` identity and `/es-es/` localization, and drop both price and currency when currency is missing/unrecognized or offers are ambiguous (`AggregateOffer` range, multiple `Offer`s). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (pre-existing shared behavior tracked in `WISHENKA-459`).
- **DoD 4–5 (Resilience & safety)**: Met. `fetcher.py`, `ssrf.py`, `service.py`, `parser.py`, `schemas.py`, `models.py`, and `rules_config.py` are untouched; SSRF checks, size/timeout limits, caching, external short-link redirect handling (`lego.build`), redirect identity checks (`redirected_off_product`), and anti-bot degradation (`anti_bot_challenge`) apply unchanged.
- **DoD 6 (Compatibility)**: Met. `LegoRule` is appended last in `_BUILTIN_RULES` (after `ZalandoRule`) and exported in `__all__`; [tests/test_temu_support.py](file:///home/src/tests/test_temu_support.py) was updated for `_BUILTIN_RULES` order, [40-code-cleanup.md](file:///home/src/ai-tasks/WISHENKA-423/40-code-cleanup.md) records `ruff check`, `ruff format --check`, and `mypy` clean (`0` issues in `348` files), and `.venv/bin/pytest tests/test_lego_support.py tests/test_temu_support.py tests/test_marketplace_cassettes.py -q` passed (`492 passed in 0.70s`).
- **Test Timeouts (`do-testing`)**: Met. [tests/test_lego_support.py](file:///home/src/tests/test_lego_support.py) declares module-level `pytestmark = pytest.mark.timeout(15)` and uses an offline per-host DNS stub (`_offline_dns`).
- **DoD 6 (Docs)**: `doc/dev/items.md` does not yet document LEGO (`lego.com/es-es`) support or the updated cassette count (`32 -> 34`). This is the planned work of **Step 8** (`td-70-dev-docs`) and must be completed before closing `WISHENKA-423`.

## Shortcuts Taken

### TD-1 Unverified live `lego.com/es-es` HTTP responses, `lego.build` short-link redirects, HTML/JSON-LD markup, and variant/set query params (Severity: High) — NON-BLOCKER (NEW)
- **Context**: Accepted risks 2–4 in [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-423/20-architecture.md). Because `lego.com` may apply WAF/anti-bot protection and bypassing CAPTCHA/anti-bot is prohibited, [tests/cassettes/marketplaces/lego_product.yaml](file:///home/src/tests/cassettes/marketplaces/lego_product.yaml) and [tests/cassettes/marketplaces/lego_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/lego_antibot.yaml) are synthetic hand-written fixtures, not live captures.
- **Impact**:
  - Product path rules (3 segments `/es-es/product/<slug>-<set-number>` or `/es-es/product/<set-number>` with 4–8 alphanumeric characters containing at least one digit), `_LEGO_VARIANT_KEYS` (`variant`, `sku`, `id`, `offer`, `offer_id`, `color`, `colour`), and `_LEGO_VARIANT_VAL_RE` (`[A-Za-z0-9_. -]{1,64}`) are based on web research rather than live responses.
  - Any unlisted variant/set query key, variant value outside `[A-Za-z0-9_. -]{1,64}`, or alternate product path format (such as extra path segments, non-4–8-char set IDs, or query-only product identifiers) degrades safely by stripping unlisted keys or returning `not_a_product_link`.
  - External short links (`lego.build/...`) rely on HTTP 30x redirects in `service.py` + `fetcher.py`; if `lego.build` uses an intermediate JS/HTML landing page, tracking interstitial, or GeoIP redirect to a non-`es-es` locale (e.g., `/en-us/product/...`), preview degrades safely without a `LegoRule` match.
  - `require_bound_offer` is left `False` so OpenGraph/Microdata and query-parameterized variant URLs are not rejected, relying on `strict_pricing=True`. If live pages lack static structured data, render prices only via client-side JS, or use custom HTML markup, preview degrades to manual price/currency entry.
- **Remediation**: Perform a manual, non-circumventing check of live `lego.com/es-es` / `www.lego.com/es-es` HTTP responses, `lego.build` short-link redirect behavior, product URLs, variant/set query keys and value formats, and HTML/JSON-LD markup; capture real responses into cassettes (`WISHENKA-445` pattern) and adjust `LegoRule` / `_LEGO_*` constants if needed.

### TD-2 No LEGO-specific anti-bot signatures in `CHALLENGE_SIGNATURES` (Severity: Medium) — NON-BLOCKER (existing `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456`)
- **Context**: Accepted risk 4 in [20-architecture.md](file:///home/src/ai-tasks/WISHENKA-423/20-architecture.md). `CHALLENGE_SIGNATURES` in `wishenka/items/service.py` was left unchanged.
- **Impact**: HTTP 403/429/503 responses and existing generic signatures (`cloudflare`, `turnstile`, `access denied`, etc.) trigger `anti_bot_challenge`, but an HTTP 200 OK WAF/anti-bot challenge page without known generic tokens or an off-product redirect would be parsed as a normal page (potentially yielding a junk `<title>` with empty `price`/`currency` under `strict_pricing=True`).
- **Remediation**: Covered by existing shared challenge-handling and real-response capture debt (`WISHENKA-444`, `WISHENKA-445`, `WISHENKA-455`, `WISHENKA-456`; no duplicate ticket needed).

## Code Quality Issues

### TD-3 Pre-existing shared marketplace debt across rules (Severity: Low) — NON-BLOCKER (existing `WISHENKA-457` / `WISHENKA-458` / `WISHENKA-459` / `WISHENKA-462`)
- **Location**: `wishenka/items/marketplaces.py` (`_parse_safe_path_url`, `LegoRule`, other marketplace rules), `wishenka/items/service.py`, `wishenka/items/parser.py`.
- **Details**:
  - `LegoRule`, `ZalandoRule`, `ZaraRule`, `IkeaRule`, `DecathlonRule`, `MediaMarktRule`, `PcComponentesRule`, and `ElCorteInglesRule` share `_parse_safe_path_url` and `BaseMarketplaceRule._filter_variant_params` in `wishenka/items/marketplaces.py`, while `AliExpressRule`, `AmazonEsRule`, `TemuRule`, and `MiraviaRule` still keep separate input-validation logic (`WISHENKA-462`).
  - Pre-existing shared marketplace debt applies unchanged: off-list redirects download the response body before `product_identity` discards it (`WISHENKA-457`), strict pricing remains opt-in per rule (`WISHENKA-458`), and degraded DTOs still default `currency` to `DEFAULT_CURRENCY` (`RUB`) (`WISHENKA-459`).

### TD-4 Regional LEGO locales and subdomains excluded by scope (Severity: Low) — NON-BLOCKER (by design / future extension)
- **Context**: `LegoRule` restricts `allowed_hosts` to `lego.com` and `www.lego.com` (`exact_domain_match=True`) and path prefix to `/es-es/product/...`, matching [10-requirements.md](file:///home/src/ai-tasks/WISHENKA-423/10-requirements.md) scope.
- **Impact**: Links from `shop.lego.com`, `ideas.lego.com`, `education.lego.com`, or other regional storefronts (`/en-us/product/...`, `/de-de/product/...`, `/fr-fr/product/...`) fall back to generic preview parsing without `LegoRule` normalization. Not a defect for `WISHENKA-423`, recorded only as a potential future extension if multi-country LEGO support is requested.

## Missing Tests

- **Live `lego.com/es-es` and `lego.build` response verification**: Only synthetic cassettes (`lego_product.yaml`, `lego_antibot.yaml`) exist; live HTTP responses, `lego.build` redirect chains, HTML/JSON-LD markup, and variant/set query keys are untested in CI (Severity: High, tracked in TD-1).
- **Duplicate variant parameter deduplication**: `LegoRule._filter_variants` passes `dedup_as_removed=True` to `_filter_variant_params`; duplicate-key deduplication is tested on `BaseMarketplaceRule` (`test_wishenka_465_shared_helpers_repro.py`) rather than via a dedicated case in [tests/test_lego_support.py](file:///home/src/tests/test_lego_support.py) (Severity: Low).

## Performance Concerns

- No new performance regressions: `_parse_safe_path_url` bounds input length (`<= 4096`), and `_LEGO_PRODUCT_RE` / `_LEGO_VARIANT_VAL_RE` use `fullmatch` with bounded character groups.
- Pre-existing off-list redirect behavior downloads the target page before `product_identity` rejects it (`WISHENKA-457`).

## Follow-up Tasks

- [x] **Step 8 (in-task, required for DoD 6)**: Update `doc/dev/items.md` with LEGO (`lego.com/es-es`) support, URL normalization, variant allowlist rules, known limitations (unverified live markup/variant params/short-link `lego.build` behavior, anti-bot fallback), and cassette count (`32 -> 34`).
- [x] **Verify live `lego.com/es-es` HTTP responses, `lego.build` short-link redirects, variant/set query params, and capture real response fixtures** (Severity: High) — check live `lego.com/es-es` / `www.lego.com/es-es` product URLs, `lego.build` redirect behavior, variant/set query keys/value alphabets, and structured-data/anti-bot HTML without bypassing anti-bot; capture real responses into cassettes and update `LegoRule` if needed (TD-1) -> [WISHENKA-481](https://pypost.atlassian.net/browse/WISHENKA-481).
- `NON-BLOCKER — existing`: Reuse `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456` (real challenge captures & anti-bot/junk-title handling), `WISHENKA-457` (off-list redirect body download), `WISHENKA-458` (strict pricing across stores), `WISHENKA-459` (degraded DTO `DEFAULT_CURRENCY` default), `WISHENKA-462` (input-validation alignment).
