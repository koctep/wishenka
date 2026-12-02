# WISHENKA-416: Technical Debt Analysis

Scope: `git diff` across [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) (`MediaMarktRule`, `_MEDIAMARKT_*`, `_BUILTIN_RULES`, `__all__`), [tests/test_temu_support.py](file:///home/src/tests/test_temu_support.py), [tests/test_mediamarkt_support.py](file:///home/src/tests/test_mediamarkt_support.py), and synthetic cassettes [tests/cassettes/marketplaces/mediamarkt_product.yaml](file:///home/src/tests/cassettes/marketplaces/mediamarkt_product.yaml) and [tests/cassettes/marketplaces/mediamarkt_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/mediamarkt_antibot.yaml), evaluated against `10-requirements.md`, `20-architecture.md` (including accepted risks 1–3), `40-code-cleanup.md`, and `50-observability.md`.

Classification: **BLOCKER** = broken, incomplete, or unsafe relative to DoD or missing pytest timeouts; **NON-BLOCKER** = accepted trade-off or deferred improvement. New follow-up items leave Jira links unset for Phase D creation; items mapping to existing debt reference the existing key without creating duplicates.

## Blocker Review

No Step 7 **BLOCKER** found:
- **DoD 1 (Recognition & URL normalization)**: Met. `MediaMarktRule` matches only `mediamarkt.es` and `www.mediamarkt.es` without ports or credentials (`exact_domain_match=True`, `allowed_hosts=_MEDIAMARKT_HOSTS`), recognizes `/es/product/<slug>-<id>.html` and `/product/<slug>-<id>.html` via `_MEDIAMARKT_PRODUCT_RE` (rejecting trailing slashes), preserves allowlisted variant/offer/seller keys (`_MEDIAMARKT_VARIANT_KEYS`) in canonical `variant_keys` order via `BaseMarketplaceRule._filter_variant_params`, strips tracking/noise parameters, normalizes to `https://www.mediamarkt.es/...`, and is idempotent. Non-product and unsafe URLs return `product_identity=None` and degrade with `not_a_product_link` without network calls.
- **DoD 2 (Data extraction & Spanish EUR pricing)**: Met. `store_name_overrides_page=True` and `strict_pricing=True` preserve `store_name="MediaMarkt"`, parse Spanish EUR price formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`), and drop both price and currency when currency is missing/unrecognized or offers are ambiguous (`AggregateOffer` range, multiple `Offer`s). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (pre-existing shared behavior tracked in `WISHENKA-459`).
- **DoD 3 (Resilience & safety)**: Met. `fetcher.py`, `ssrf.py`, `service.py`, `parser.py`, `schemas.py`, `models.py`, and `rules_config.py` are untouched; SSRF checks, size/timeout limits, caching, redirect identity checks (`redirected_off_product`), and anti-bot degradation (`anti_bot_challenge`) apply unchanged.
- **DoD 4 (Compatibility)**: Met. `MediaMarktRule` is appended last in `_BUILTIN_RULES` (after `PcComponentesRule`) and exported in `__all__`; `tests/test_temu_support.py` was updated for `_BUILTIN_RULES` order, and `40-code-cleanup.md` records `make analyze` clean (`0` issues in `343` files) and `1126 passed in 1.57s` across marketplace tests.
- **Test Timeouts (`do-testing`)**: Met. `tests/test_mediamarkt_support.py` declares module-level `pytestmark = pytest.mark.timeout(15)` and uses an offline per-host DNS stub (`_offline_dns`).
- **DoD 5 (Docs)**: `doc/dev/items.md` does not yet document MediaMarkt support or the updated cassette count (`22 -> 24`). This is the planned work of **Step 8** (`td-70-dev-docs`) and must be completed before closing `WISHENKA-416`.

## Shortcuts Taken

### TD-1 Unverified live MediaMarkt HTML markup, product URL patterns, Mirakl offer/variant query params, and short-link domains (Priority: High) — NON-BLOCKER (NEW)
- **Context**: Accepted risks 2–3 in `20-architecture.md`. Because `mediamarkt.es` uses Cloudflare/Akamai anti-bot protection and bypassing CAPTCHA/anti-bot is prohibited, `tests/cassettes/marketplaces/mediamarkt_product.yaml` and `mediamarkt_antibot.yaml` are synthetic hand-written fixtures, not live captures.
- **Impact**:
  - Product path rules (`/es/product/...` and `/product/...` with `_MEDIAMARKT_PRODUCT_RE`), `_MEDIAMARKT_VARIANT_KEYS` (`offerid`, `offer_id`, `offer`, `sellerid`, `seller_id`, `seller`, `sku`, `sku_id`, `model`, `variant`, `color`, `size`, `capacity`, `id`), and `_MEDIAMARKT_VARIANT_VAL_RE` (`[A-Za-z0-9_.-]{1,64}`) are based on web research rather than live responses.
  - Note: `BaseMarketplaceRule._filter_variant_params` already canonicalizes retained query parameters in the declaration order of `_MEDIAMARKT_VARIANT_KEYS`, so parameter reordering across redirects does not cause false `redirected_off_product` mismatches. However, any unlisted Mirakl offer/variant query key, variant value outside `[A-Za-z0-9_.-]{1,64}` (e.g. spaces or `%`-encoded characters), alternate product path format, or separate share/short-link domain degrades safely to `not_a_product_link`, `redirected_off_product`, or strips the unlisted/invalid query key.
  - `require_bound_offer` is left `False` (`20-architecture.md` Q&A) so OpenGraph/Microdata and query-parameterized variant/offer URLs are not rejected, relying on `strict_pricing=True`. If live pages lack structured data or use JS-rendered pricing, preview degrades to manual price/currency entry.
- **Remediation**: Perform a manual, non-circumventing check of live `mediamarkt.es` / `www.mediamarkt.es` product URLs, Mirakl marketplace offer/variant query keys and value formats, share/short-link domains, and HTML/JSON-LD markup; capture real responses into cassettes (`WISHENKA-445` pattern) and adjust `_MEDIAMARKT_*` constants if needed.

### TD-2 No MediaMarkt-specific anti-bot signatures in `CHALLENGE_SIGNATURES` (Priority: Medium) — NON-BLOCKER (existing `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456`)
- **Context**: Accepted risk 3 in `20-architecture.md`. `CHALLENGE_SIGNATURES` in `wishenka/items/service.py` was left unchanged.
- **Impact**: HTTP 403/429/503 responses and existing generic signatures (`cloudflare`, `turnstile`, `access denied`, etc.) trigger `anti_bot_challenge`, but an HTTP 200 OK challenge page without known generic tokens or an off-product redirect would be parsed as a normal page (potentially yielding a junk `<title>` with empty `price`/`currency` under `strict_pricing=True`).
- **Remediation**: Covered by existing shared challenge-handling and real-response capture debt (`WISHENKA-444`, `WISHENKA-445`, `WISHENKA-455`, `WISHENKA-456`; no duplicate ticket needed).

## Code Quality Issues

### TD-3 Pre-existing shared marketplace debt across rules (Priority: Low) — NON-BLOCKER (existing `WISHENKA-457` / `WISHENKA-458` / `WISHENKA-459` / `WISHENKA-462`)
- **Location**: `wishenka/items/marketplaces.py` (`_parse_safe_path_url`, `MediaMarktRule`, other marketplace rules), `wishenka/items/service.py`, `wishenka/items/parser.py`.
- **Details**:
  - `MediaMarktRule`, `PcComponentesRule`, and `ElCorteInglesRule` share `_parse_safe_path_url` and `BaseMarketplaceRule._filter_variant_params` in `wishenka/items/marketplaces.py`, while `AliExpressRule`, `AmazonEsRule`, `TemuRule`, and `MiraviaRule` still keep separate input-validation logic (`WISHENKA-462`).
  - Pre-existing shared marketplace debt applies unchanged: off-list redirects download the response body before `product_identity` discards it (`WISHENKA-457`), strict pricing remains opt-in per rule (`WISHENKA-458`), and degraded DTOs still default `currency` to `DEFAULT_CURRENCY` (`RUB`) (`WISHENKA-459`).

## Missing Tests

- **Live MediaMarkt response verification**: Only synthetic cassettes (`mediamarkt_product.yaml`, `mediamarkt_antibot.yaml`) exist; live HTML/JSON-LD markup, Mirakl offer/variant query keys, and short-link redirects are untested in CI (tracked in TD-1).
- **Duplicate variant parameter deduplication**: `MediaMarktRule._filter_variants` passes `dedup_as_removed=True` to `_filter_variant_params`; duplicate-key deduplication is tested on `BaseMarketplaceRule` (`test_wishenka_465_shared_helpers_repro.py`) rather than via a dedicated case in `tests/test_mediamarkt_support.py`.

## Performance Concerns

- No new performance regressions: `_parse_safe_path_url` bounds input length (`<= 4096`) and `MediaMarktRule._identify` uses linear/anchored regexes.
- Pre-existing off-list redirect behavior downloads the target page before `product_identity` rejects it (`WISHENKA-457`).

## Follow-up Tasks

- [x] **Step 8 (in-task, required for DoD)**: Update `doc/dev/items.md` with MediaMarkt support, URL normalization, variant/offer allowlist rules, known limitations (Cloudflare/Akamai anti-bot, unverified live markup/Mirakl offer params/short-links), and cassette count (`22 -> 24`).
- [ ] **Verify live MediaMarkt URLs, Mirakl offer/variant query keys, `_MEDIAMARKT_VARIANT_VAL_RE`, short-link domains, and capture real response fixtures** (Priority: High) — check live `mediamarkt.es` / `www.mediamarkt.es` product URLs, Mirakl marketplace offer/variant parameters and value alphabets, share/short-link redirects, and structured-data/anti-bot HTML without bypassing anti-bot; capture real responses into cassettes and update `MediaMarktRule` if needed (TD-1). Jira: [WISHENKA-476](https://pypost.atlassian.net/browse/WISHENKA-476)
- `NON-BLOCKER — existing`: Reuse `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456` (real challenge captures & anti-bot/junk-title handling), `WISHENKA-457` (off-list redirect body download), `WISHENKA-458` (strict pricing across stores), `WISHENKA-459` (degraded DTO `DEFAULT_CURRENCY` default), `WISHENKA-462` (input-validation alignment).
