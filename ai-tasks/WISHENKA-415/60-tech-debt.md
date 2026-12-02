# WISHENKA-415: Technical Debt Analysis

Scope: `git diff` across [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) (`_parse_safe_path_url`, `PcComponentesRule`, `_PCCOMPONENTES_*`, `_BUILTIN_RULES`, `__all__`), [tests/test_temu_support.py](file:///home/src/tests/test_temu_support.py), [tests/test_pccomponentes_support.py](file:///home/src/tests/test_pccomponentes_support.py), and synthetic cassettes [tests/cassettes/marketplaces/pccomponentes_product.yaml](file:///home/src/tests/cassettes/marketplaces/pccomponentes_product.yaml) and [tests/cassettes/marketplaces/pccomponentes_antibot.yaml](file:///home/src/tests/cassettes/marketplaces/pccomponentes_antibot.yaml), evaluated against `10-requirements.md`, `20-architecture.md` (including accepted risks 1–3), `40-code-cleanup.md`, and `50-observability.md`.

Classification: **BLOCKER** = broken, incomplete, or unsafe relative to DoD or missing pytest timeouts; **NON-BLOCKER** = accepted trade-off or deferred improvement. New follow-up items leave Jira links unset for Phase D creation; items mapping to existing debt reference the existing key without creating duplicates.

## Blocker Review

No Step 7 **BLOCKER** found:
- **DoD 1 (Recognition & URL normalization)**: Met. `PcComponentesRule` matches only `pccomponentes.com` and `www.pccomponentes.com` without ports or credentials (`exact_domain_match=True`, `allowed_hosts=_PCCOMPONENTES_HOSTS`), recognizes single-segment product slugs (`_PCCOMPONENTES_SLUG_RE` excluding `_PCCOMPONENTES_NON_PRODUCT_SLUGS`) and saved PC configurator URLs (`/configurador/<id>` via `_PCCOMPONENTES_CONFIG_ID_RE`), preserves allowlisted variant/configurator/seller keys (`_PCCOMPONENTES_VARIANT_KEYS`), strips tracking/noise parameters, normalizes to `https://www.pccomponentes.com/...`, and is idempotent. Non-product and unsafe URLs return `product_identity=None` and degrade with `not_a_product_link` without network calls.
- **DoD 2 (Data extraction & Spanish EUR pricing)**: Met. `store_name_overrides_page=True` and `strict_pricing=True` preserve `store_name="PcComponentes"`, parse Spanish EUR price formats (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`), and drop both price and currency when currency is missing/unrecognized or offers are ambiguous (`AggregateOffer` range, multiple `Offer`s). Degraded DTOs keep `DEFAULT_CURRENCY` (`RUB`) with `price=None` (pre-existing shared behavior tracked in `WISHENKA-459`).
- **DoD 3 (Resilience & safety)**: Met. `fetcher.py`, `ssrf.py`, `service.py`, `parser.py`, `schemas.py`, `models.py`, and `rules_config.py` are untouched; SSRF checks, size/timeout limits, caching, redirect identity checks (`redirected_off_product`), and anti-bot degradation (`anti_bot_challenge`) apply unchanged.
- **DoD 4 (Compatibility)**: Met. `PcComponentesRule` is appended last in `_BUILTIN_RULES` (after `ElCorteInglesRule`) and exported in `__all__`; `tests/test_temu_support.py` was updated for `_BUILTIN_RULES` order, and `40-code-cleanup.md` records `make analyze` clean (`0` issues in `342` files) and `1062 passed in 1.47s` across marketplace tests.
- **Test Timeouts (`do-testing`)**: Met. `tests/test_pccomponentes_support.py` declares module-level `pytestmark = pytest.mark.timeout(15)` and uses an offline per-host DNS stub (`_offline_dns`).
- **DoD 5 (Docs)**: `doc/dev/items.md` does not yet document PcComponentes support or the updated cassette count (`20 -> 22`). This is the planned work of **Step 8** (`td-70-dev-docs`) and must be completed before closing `WISHENKA-415`.

## Shortcuts Taken

### TD-1 Unverified live PcComponentes HTML markup, URL/slug patterns, configurator/variant query params, and short-link domains (Priority: High) — NON-BLOCKER (NEW)
- **Context**: Accepted risks 1–3 in `20-architecture.md`. Because `pccomponentes.com` uses Cloudflare anti-bot protection and bypassing CAPTCHA/anti-bot is prohibited, `tests/cassettes/marketplaces/pccomponentes_product.yaml` and `pccomponentes_antibot.yaml` are synthetic hand-written fixtures, not live captures.
- **Impact**:
  - Product slug heuristic (`_PCCOMPONENTES_SLUG_RE`: `>= 2` hyphens, alphanumeric segments only, no dots, excluding `_PCCOMPONENTES_NON_PRODUCT_SLUGS`), configurator path regex (`^/configurador/(?P<id>[A-Za-z0-9_-]{4,64})$`), `_PCCOMPONENTES_VARIANT_KEYS` (`offer`, `offer_id`, `seller`, `seller_id`, `variant`, `sku`, `sku_id`, `color`, `size`, `talla`, `config`, `id`), and `_PCCOMPONENTES_VARIANT_VAL_RE` (`[A-Za-z0-9_.-]{1,64}`) are based on web research rather than live responses.
  - Multi-word category slugs with 2+ hyphens not listed in `_PCCOMPONENTES_NON_PRODUCT_SLUGS` (e.g. `/placas-base-amd`) pass static URL recognition and only degrade at fetch/parse time; conversely, any live product slug with fewer than 2 hyphens (e.g. `/iphone-15`) or dots, any unlisted variant/configurator query key, or any separate share/short-link domain degrades safely to `not_a_product_link` or `redirected_off_product` (or strips the unlisted query key).
  - `require_bound_offer` is left `False` (`20-architecture.md` Q&A) so OpenGraph/Microdata and query-parameterized variant URLs are not rejected, relying on `strict_pricing=True`. If live pages lack structured data or use JS-rendered pricing, preview degrades to manual price/currency entry.
- **Remediation**: Perform a manual, non-circumventing check of live `pccomponentes.com` / `www.pccomponentes.com` product slugs, `/configurador/<id>` links, variant/marketplace offer query keys, share/short-link domains, and HTML/JSON-LD markup; capture real responses into cassettes (`WISHENKA-445` pattern) and adjust `_PCCOMPONENTES_*` constants if needed.

### TD-2 No PcComponentes-specific anti-bot signatures in `CHALLENGE_SIGNATURES` (Priority: Medium) — NON-BLOCKER (existing `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456`)
- **Context**: Accepted risk 3 in `20-architecture.md`. `CHALLENGE_SIGNATURES` in `wishenka/items/service.py` was left unchanged.
- **Impact**: HTTP 403/429/503 responses and existing generic signatures (`cloudflare`, `turnstile`, `access denied`, etc.) trigger `anti_bot_challenge`, but an HTTP 200 OK challenge page without known generic tokens or an off-product redirect would be parsed as a normal page (potentially yielding a junk `<title>` with empty `price`/`currency` under `strict_pricing=True`).
- **Remediation**: Covered by existing shared challenge-handling and real-response capture debt (`WISHENKA-444`, `WISHENKA-445`, `WISHENKA-455`, `WISHENKA-456`; no duplicate ticket needed).

### TD-3 Variant query parameter order sensitivity in `product_identity` and strict value alphabet (Priority: Low) — NON-BLOCKER (NEW)
- **Context**: `PcComponentesRule.product_identity` returns `f"{pid}?{urlencode(kept)}"` preserving input parameter order, and `_PCCOMPONENTES_VARIANT_VAL_RE` restricts values to `[A-Za-z0-9_.-]{1,64}`.
- **Impact**: If a server redirect reorders two retained variant/configurator/seller parameters (e.g. `?offer=1&color=negro` -> `?color=negro&offer=1`), `product_identity` differs and triggers `redirected_off_product`. Variant values containing spaces, `+`, `%`-encoding, or more than 64 characters are dropped by `_filter_variant_params`.
- **Remediation**: Evaluate sorting `kept` in `product_identity` (if parameter order is non-semantic) and verify `_PCCOMPONENTES_VARIANT_VAL_RE` against real variant/configurator values.

## Code Quality Issues

### TD-4 Pre-existing shared marketplace debt across rules (Priority: Low) — NON-BLOCKER (existing `WISHENKA-457` / `WISHENKA-458` / `WISHENKA-459` / `WISHENKA-462`)
- **Location**: `wishenka/items/marketplaces.py` (`_parse_safe_path_url`, `PcComponentesRule`, other marketplace rules), `wishenka/items/service.py`, `wishenka/items/parser.py`.
- **Details**:
  - `PcComponentesRule` and `ElCorteInglesRule` now share `_parse_safe_path_url` in `wishenka/items/marketplaces.py`, while `AliExpressRule`, `AmazonEsRule`, `TemuRule`, and `MiraviaRule` still keep separate input-validation logic (`WISHENKA-462`).
  - Pre-existing shared marketplace debt applies unchanged: off-list redirects download the response body before `product_identity` discards it (`WISHENKA-457`), strict pricing remains opt-in per rule (`WISHENKA-458`), and degraded DTOs still default `currency` to `DEFAULT_CURRENCY` (`RUB`) (`WISHENKA-459`).

## Missing Tests

- **Live PcComponentes response verification**: Only synthetic cassettes (`pccomponentes_product.yaml`, `pccomponentes_antibot.yaml`) exist; live HTML/JSON-LD markup, `/configurador/<id>` pages, variant query keys, and short-link redirects are untested in CI (tracked in TD-1).
- **Duplicate variant parameter deduplication**: `PcComponentesRule._filter_variants` passes `dedup_as_removed=True` to `_filter_variant_params`; duplicate-key deduplication is tested on `BaseMarketplaceRule` (`test_wishenka_465_shared_helpers_repro.py`) rather than via a dedicated case in `tests/test_pccomponentes_support.py`.

## Performance Concerns

- No new performance regressions: `_parse_safe_path_url` bounds input length (`<= 4096`) and `PcComponentesRule._identify` uses linear/anchored regexes.
- Pre-existing off-list redirect behavior downloads the target page before `product_identity` rejects it (`WISHENKA-457`).

## Follow-up Tasks

- [x] **Step 8 (in-task, required for DoD 5)**: Update `doc/dev/items.md` with PcComponentes support, URL normalization, `/configurador/<id>` and variant allowlist rules, known limitations (Cloudflare anti-bot, unverified live markup/slugs/short-links), and cassette count (`20 -> 22`).
- [ ] **Verify live PcComponentes URLs, `/configurador/<id>` links, variant query keys, short-link domains, and capture real response fixtures** (Priority: High) — check live `pccomponentes.com` / `www.pccomponentes.com` product slugs, configurator links, variant/marketplace offer parameters, share/short-link redirects, and structured-data/anti-bot HTML without bypassing anti-bot; capture real responses into cassettes and update `PcComponentesRule` if needed (TD-1). Jira: [WISHENKA-474](https://pypost.atlassian.net/browse/WISHENKA-474)
- [ ] **Canonicalize variant parameter order in `PcComponentesRule.product_identity` and review `_PCCOMPONENTES_VARIANT_VAL_RE`** (Priority: Low) — evaluate sorting retained variant tuples in `product_identity` to prevent false `redirected_off_product` on param reordering and verify variant/configurator value characters against live links (TD-3). Jira: [WISHENKA-475](https://pypost.atlassian.net/browse/WISHENKA-475)
- `NON-BLOCKER — existing`: Reuse `WISHENKA-444` / `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456` (real challenge captures & anti-bot/junk-title handling), `WISHENKA-457` (off-list redirect body download), `WISHENKA-458` (strict pricing across stores), `WISHENKA-459` (degraded DTO `DEFAULT_CURRENCY` default), `WISHENKA-462` (input-validation alignment).
