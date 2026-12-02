# WISHENKA-411: Technical Debt Analysis

Scope: `git diff` of `wishenka/items/marketplaces.py`, `parser.py`, `service.py`, `models.py`, `schemas.py`, plus
`tests/test_aliexpress_support.py` and the cassettes `aliexpress_product.yaml` / `aliexpress_antibot.yaml`, checked
against `10-requirements.md`, `20-architecture.md`, `40-code-cleanup.md`, `50-observability.md`. The sibling
`ai-tasks/WISHENKA-410/60-tech-debt.md` was used for format and for already-ticketed debt.

Classification: **BLOCKER** = broken, incomplete or unsafe relative to the acceptance criteria (DoD) of this task;
**NON-BLOCKER** = deferred improvement. Jira fields for NEW items are left empty for the orchestrator; items that
duplicate debt already ticketed in WISHENKA-410 carry the existing key and are marked "existing, not re-created".

## Blocker Review

No BLOCKER found. Each DoD item was checked independently against the code (not only against the earlier steps):

- **DoD 1 (recognition, cleaning): met.** `AliExpressRule.matches_host` accepts exactly the five hosts; `get_rule`
  checks the raw host (`_raw_host`), so `www.ru.aliexpress.com` is not matched even though `www.` is stripped for
  `matches`. `product_identity` accepts `/item/<id>.html`, `/item/<slug>/<id>.html`, `/i/<id>.html` with `\d{8,20}`;
  credentials and a malformed port give `None`. `clean_url` keeps only `sku_id` (alias `skuId`, numeric), drops the
  fragment, always emits `https://www.aliexpress.com/item/<id>.html[?sku_id=<n>]`. Probed offline: `.ru` + `sku_id`,
  a custom port, `skuAttr`, duplicate `sku_id` all give the documented result; idempotent. Non-product links on the five
  hosts fall back to the generic cleaner and the service skips the network (`not_a_product_link`). Caveats, not
  failures of the DoD wording: the variant is preserved only when it travels in `sku_id` (TD-9), and the one canonical
  host is a requirement-mandated choice with a catalog risk (TD-5).
- **DoD 2 (extraction): met for parsed pages, with one accepted deviation.** Strict mode empties BOTH price and
  currency when the price is a range/several distinct offers (`_offers_price_is_ambiguous`, list/strikethrough prices
  pruned), when the currency is ambiguous (`$`, `¥`, no code) or absent. Offline probe: OG `12.34` + `USD` gives
  `12.34 / USD`; shell pages give `None / None`. The deviation: on degraded DTOs (anti-bot, non-product link,
  off-product redirect) `currency` keeps the schema default `RUB` while `price is None`, and the hidden form field falls
  back to `DEFAULT_CURRENCY` when `currency is None`; DoD 2 literally says no default currency is substituted
  (TD-8; confirmed at Step 2, pinned by test 26). The number-without-currency is never shown, so the user-visible
  intent holds.
- **DoD 3 (resilience, safety): met.** `fetcher.py`, `ssrf.py`, timeouts and size limits are untouched (diff touches
  only the five listed files). Redirects stay SSRF-validated per hop; a redirect off the five hosts, to a non-product
  page, or to another product id degrades to `redirected_off_product` with the clean source URL and store kept; the
  anti-bot/403/503 paths degrade as before. Real responses could not be obtained and this is recorded (TD-3), which DoD 3
  explicitly allows.
- **DoD 4 (compatibility): met.** `matches_host`, `strict_pricing`, `requires_product_url`, `product_identity` default
  to the old behavior; `extract_currency(..., allow_ambiguous_symbols=True)` is unchanged by default; `currency` default
  value unchanged. `tests/test_aliexpress_support.py` was re-run for this step: 232 passed. Roadmap records the full
  `make test` (3448 passed, 2 skipped) and a clean `make analyze` at Step 6.
- **DoD 5 (tests and docs): tests met, documentation pending.** Tests are offline, carry a module-level
  `pytest.mark.timeout(15)` (no missing-timeout blocker) and cover link forms, strict pricing, redirects, anti-bot,
  guards for other stores/hosts. **Documentation gap**: `doc/dev/items.md` has no AliExpress mention. This is the
  explicit work of Step 8 (runs AFTER this step), recorded as TD-14 "required in Step 8"; it is not a Step 7 defect, but
  if Step 8 skips it, DoD 5 is not met and that WOULD be a BLOCKER for closing the task.

## Shortcuts Taken

### TD-1 Unverified AliExpress anti-bot signatures `_____tmd_____`, `x5secdata`, `baxia-dialog` (priority: Medium) - NON-BLOCKER (accepted, architecture residual risk 6)

`service.py` `CHALLENGE_SIGNATURES` gained these three lowercase tokens; `_is_challenge` matches them as bare substrings of
the whole response body. They come from general descriptions of AliExpress protection, were not confirmed by any real
response (search did not confirm them, bypass is out of scope) and are covered only by synthetic bodies and a synthetic
403 cassette. Two failure modes: a real challenge page using other markers is not detected on 200 OK (then the page is
extracted as normal: junk title possible, see TD-4); a legitimate product page that embeds one token (for example a
shared script bundle mentioning `baxia`/`x5secdata`) is degraded to manual entry. Both end in the specified safe
degradation, no wrong price and no security effect. NON-BLOCKER honestly: failure is graceful and the tokens are narrow.
Follow-up: confirm the token set against real captured challenge/product responses (manual, outside CI), prefer
structural detection (short body, title, redirect to `/punish`) over body substrings. Related to, but separate from,
TD-2.

### TD-2 Broad `waf` / `turnstile` / `access denied` substring signatures (priority: Medium) - NON-BLOCKER (existing, not re-created)

Pre-existing and unchanged by this task: a product page containing "waf" in script/CSS (or any bare broad token) is
treated as a challenge. AliExpress pages are script-heavy, so the false-positive exposure applies here too. The new
signatures were deliberately narrow and do not worsen it. Ticketed in WISHENKA-410: **WISHENKA-444**.

### TD-3 Synthetic fixtures; no real response ever verified; shared iPhone UA and ru-RU headers (priority: High) - NON-BLOCKER (existing, not re-created)

Both cassettes are hand-written (`# Synthetic fixture (WISHENKA-411)`): a JSON-LD `Product` + OG page and a 403 page.
No real AliExpress product, challenge or redirect response was ever captured, so everything is unverified against
production: that the product page serves JSON-LD/OG at all to a non-browser client, that `sku_id` is the variant key,
that product ids are shared across `.com`/`.ru`, and the real challenge markup. The shared fetcher sends an iPhone
User-Agent and `Accept-Language: ru-RU`, which determines which layout, language and currency AliExpress serves. The
failure mode is the specified degradation (empty fields), so NON-BLOCKER, but the High priority stands: it decides
whether the feature auto-fills anything in production. Covers real-response capture, replacing the synthetic cassettes
and a per-host header profile. Ticketed in WISHENKA-410: **WISHENKA-445** (the "desktop-only selectors" part does not
apply: AliExpress has no store-specific selectors by design, see TD-4).

### TD-4 No markup / embedded-JSON fallback layer: fill rate depends on JSON-LD/OG presence; generic `<title>` accepted (priority: Medium) - NON-BLOCKER (accepted decision, architecture "no fallback layer")

Unlike Amazon.es, AliExpress uses only the generic cascade (JSON-LD, OpenGraph, Microdata, `<title>`). The architecture
documents the decision (no invented selectors, no contract on unseen markup), but its consequences are real: product
pages that render data only through an embedded application JSON give an empty or partial card. Verified offline: for a
shell page `<title>AliExpress</title>` and for `<title>Captcha Interception</title>` with no known token, the extractor
returns `title` = that text, `price/currency = None/None`, `store = AliExpress`, i.e. a junk title can be written into
the card (`is_fallback` stays False) because the raw `<title>` fallback is only suppressed for Amazon. This is the
gap between "page gives no data, fields stay empty" (DoD 2) and a page whose only data is a non-product title; it is
accepted as low harm (the author sees and can edit the title) and is not a security issue. Follow-up: after real responses
exist (TD-3), evaluate the embedded JSON (`window.runParams`-style data), and decide whether to ignore the generic
`<title>` for store rules with `requires_product_url`.

### TD-5 Canonical host `www.aliexpress.com` for all five hosts; `.ru` catalog and currency differences (priority: High) - NON-BLOCKER (accepted by DoD 1 + review; real correctness risk, unverified)

Verified in code: any of the five hosts, including `aliexpress.ru` / `www.aliexpress.ru`, is canonicalized to
`https://www.aliexpress.com/item/<id>.html[?sku_id=<n>]` and that canonical string is BOTH the stored link
(`preview.url`) and the URL that is fetched. Consequences: (a) an `aliexpress.ru` link is never fetched on `.ru`: price,
currency and title come from `.com`, with whatever geolocation/currency `.com` serves to the server, which may differ
from what the author saw; (b) if the `.ru` catalog is separate (different offer, different currency, a product that
exists only on `.ru`), the saved link may point to another or missing product and the giver is sent to `.com`;
(c) the redirect identity check compares only the numeric id, so a `.com -> .ru` hop with the same id is accepted as
the same product. DoD 1 explicitly requires ONE canonical form for region-only differences, and the architecture states
the residual risk, so this is an informed choice and not a DoD violation. It is NOT proven harmless: there is no real
data either way. Rated High because a wrong product/price is the one failure here that does not degrade to manual
entry. NON-BLOCKER only because it is requirement-mandated and cannot be verified without real responses.
Follow-up: verify id sharing and catalog/currency behavior of `.com` vs `.ru` on real data; if they differ, either keep
the source host family (canonicalize within `.com` and within `.ru` separately) or record the source region; revisit
DoD 1 with the product owner.

### TD-6 Off-list redirect target is still fetched, then discarded (priority: Medium) - NON-BLOCKER (accepted, architecture residual risk 7)

Verified: `fetcher.py` follows redirects (`follow_redirects=True`) and validates each hop with the SSRF policy, but the
service only compares `product_identity(response_url)` AFTER the whole redirect chain has been read. A redirect to
`login.aliexpress.com`, `m.aliexpress.com`, the home page or `/_____tmd_____/punish` is therefore requested and read
(within the same time and size limits) and then dropped as `redirected_off_product`. Costs: wasted bandwidth/latency per
affected request, and the service touches a host outside the five-host scope (after SSRF checks). Not a security
bypass and not a user-visible error. Also: the `HTTPStatusError` branch (403/429/503 after a redirect) does not run the
identity check and labels the store from the response URL (`effective_store`, pre-existing), so a redirect to a foreign
host that answers 403 can yield that host's store name in the degraded card. Follow-up: decide redirects per hop in the
fetcher (abort before reading a body from an off-list target), reuse `product_identity` there, and use the source URL's
store name on the error branch.

### TD-7 Strict pricing only for AliExpress; other stores keep the `$`/`¥` guess and first-offer/`lowPrice` pick (priority: Medium) - NON-BLOCKER (accepted, architecture residual risk 8)

`strict_pricing` is a rule attribute set only by `AliExpressRule`. For every other store `extract_currency` still maps
`$` to USD and `¥` to CNY (including `R$`, `A $`, `C$`) and `_extract_offer_pricing` still takes the first valid offer or
`lowPrice` of an `AggregateOffer`, so a wrong currency or a range's lower bound can still be shown. DoD 4 requires that
other stores do not change, so this is not a defect of this task; it is an inconsistency in product behavior that the
task now makes visible. Follow-up: separate task to extend strict mode to other stores with their own real-data
validation and a migration decision for the existing default-currency behavior. Adjacent to WISHENKA-452 and
WISHENKA-450 but a different item.

### TD-8 `currency` widened to `str | None`; degraded DTOs keep `RUB` and the form falls back to `DEFAULT_CURRENCY` (priority: Medium) - NON-BLOCKER (accepted deviation, review-confirmed at Step 2)

`ExtractedMetadata.currency` and `ItemPreviewDTO.currency` are now `str | None` with an unchanged default, because a
parsed AliExpress page can legitimately have no price currency. Debt: (a) the "currency is empty" state is expressed
two ways: `None` on a parsed page with ambiguous currency, but `DEFAULT_CURRENCY` (`RUB`) on all degraded DTOs, while the
price is `None` in both; (b) the hidden form field `currency` uses `preview.currency or DEFAULT_CURRENCY`
(`item_preview_card.html:8`), so a user who then types a price manually gets `RUB` pre-set even for an AliExpress page
whose real currency is unknown (this contradicts the spirit of "no default currency", although the number-without-
currency is never displayed); (c) the API may now return `currency: null` for the preview, a contract change for any
external consumer; (d) the type change is not mirrored anywhere else (`gifted_view` is already `None`-safe, no other
consumer was audited beyond the template and that view). Follow-up: make the empty-currency state uniform on degraded
DTOs and make the form require an explicit currency choice when the preview gives none; document `currency: null`.

### TD-9 `skuAttr`, short "Share" links and other non-canonical AliExpress forms are unsupported (priority: Medium) - NON-BLOCKER (accepted, architecture residual risk 3; NEW AliExpress item, not WISHENKA-446 which is Amazon)

Only `sku_id` / `skuId` carries a variant. The legacy `skuAttr=14:200003528#...` form is dropped (unverifiable value
format), so such a link is canonicalized WITHOUT a variant: the variant selection is lost (DoD 1 "variant not lost"
holds only for `sku_id`) and the page that is fetched is the default offer, so a shown price may belong to a different
variant than the author chose (strict mode empties it only when the page itself shows a range). Not handled either:
short links (`a.aliexpress.com/_xxx`, `s.click.aliexpress.com`), `m.`/`a.`/`es.`/`fr.` hosts (by design out of scope,
generic behavior kept), `www.ru.aliexpress.com` (explicitly out), product ids shorter than 8 or longer than 20 digits
(regex `\d{8,20}`; such a link is treated as non-product and goes to manual entry), and the `http(s)://host:port` form is
accepted and the port silently dropped. Whether `sku_id` is really the variant key on real links is itself unverified
(TD-3). Follow-up: verify on real links, add `skuAttr` handling if values are stable, decide on SSRF-safe short-link
resolution and on a controlled expansion of the host list.

## Code Quality Issues

### TD-10 Parser <-> marketplaces lazy imports and store-specific branches (priority: Medium) - NON-BLOCKER (existing, not re-created; this task made it one lazy import worse)

`parser.py` already imports `MarketplaceRegistry` lazily (cycle with `marketplaces.py` importing `extract_domain`) in
`derive_store_name` and `_is_amazon_es`. This task added a third copy: `_lookup_rule` (`try/except ImportError`
returning `None`), used only to read `strict_pricing`. A swallowed `ImportError` would silently turn strict pricing off
for AliExpress (the wrong price/currency guess would come back) instead of failing loudly. The extractor also now has
two kinds of store-specific logic (Amazon flags and the `strict` switch). Ticketed in WISHENKA-410: **WISHENKA-450**.
Suggested addition to that ticket: move `extract_domain` to a neutral module so the registry can be imported at the top
and pass the rule or `strict` flag in from the service rather than re-looking it up.

### TD-11 Rule resolved several times per request; this task added another `get_rule` call site (priority: Low) - NON-BLOCKER (existing, not re-created)

`ItemPreviewService.fetch_preview` now calls `MarketplaceRegistry.get_rule(target_url)` itself (to read
`requires_product_url`), in addition to `MarketplaceRegistry.clean_url`, the service/parser `derive_store_name`, the
parser `_is_amazon_es` and the new parser `_lookup_rule`. Each emits the DEBUG event `marketplace_rule_matched`, so
event counting per request is inflated further, and `_raw_host` is recomputed on each lookup. Behavior is correct and
the cost is negligible. Ticketed: **WISHENKA-451**.

### TD-12 Hard-coded AliExpress allowlists and regexes (priority: Low) - NON-BLOCKER (existing, not re-created)

In `marketplaces.py`: `_ALIEXPRESS_HOSTS`, `_ALIEXPRESS_PRODUCT_PATH_RE`, `_ALIEXPRESS_VARIANT_KEYS`,
`_ALIEXPRESS_VARIANT_VALUE_RE`, the `domains` tuple and the canonical host/path; in `parser.py`: `_LIST_PRICE_SUFFIXES`,
`_PRICE_FIELDS`, depth/node limits (16/200); in `service.py`: the three signatures. `_BUILTIN_RULES` is always-on and
not configurable through the external rules file. Ticketed: **WISHENKA-452**; move these together with the Amazon
constants.

### TD-13 Cassette tooling uses the generic `clean_url` (priority: Low) - NON-BLOCKER (existing, not re-created)

`wishenka/items/cassettes.py` still normalizes URLs with the generic cleaner, while the service uses
`MarketplaceRegistry.clean_url`. The two AliExpress cassettes use canonical URIs (`CANON_SKU` and `CANON`), so the
current tests pass, but recording a real cassette from a dirty AliExpress link (needed for TD-3) would produce a key that
the service never requests (the plan item 8 test shows `CassetteMissError` for non-canonical request URLs). Ticketed:
**WISHENKA-453**.

## Missing Tests

### TD-14 Documentation for Step 8 (priority: High for Step 8) - NON-BLOCKER for Step 7, required in Step 8 (Step 8 follow-through, NOT a Jira debt ticket)

`doc/dev/items.md` has no AliExpress mention (verified by the DoD review above). Step 8 must document: the supported
store list; `AliExpressRule` (five exact hosts, `www.ru.aliexpress.com` and other subdomains explicitly out), the
canonical form and `sku_id` allowlist, non-product links (`not_a_product_link`) and redirect identity check
(`redirected_off_product`) with the two new `fallback_reason` values; strict pricing (empty price AND currency when
ambiguous, `US $` explicit, list/strikethrough prices ignored) and `currency: null`; the new `BaseMarketplaceRule`
hooks (`strict_pricing`, `requires_product_url`, `matches_host`, `product_identity`); the three new
`CHALLENGE_SIGNATURES`; the new log events (`item_preview_non_product_link`, `item_preview_redirect_rejected`,
`strict_price_dropped`, `strict_list_price_ignored`); and the known limitations TD-1, TD-3, TD-4, TD-5, TD-6, TD-8,
TD-9. If Step 8 skips this, DoD 5 becomes an open gap (BLOCKER for closing). Orchestrator: do not create a Jira ticket
for this item.

### TD-15 Test gaps (AliExpress-specific) (priority: Low) - NON-BLOCKER (NEW; WISHENKA-447 covers Amazon test gaps only)

- No real AliExpress response in any test (TD-3); all fixtures are synthetic.
- No test exercises the preview CACHE path with AliExpress: the identity check also runs on `cached.urls[-1]`, but no
  test uses `PreviewCache` (the test file contains no cache setup), so that branch is unverified.
- No test for a redirect followed by 403/429/503 (the `HTTPStatusError` branch has no identity check, TD-6), nor for a
  redirect chain with several allowed hops.
- No test for the junk-`<title>` shell page (TD-4), nor for localized challenge pages.
- No test that a legitimate page containing one of the new tokens is degraded (documents TD-1) and no test pinning
  `sku_id` + `skuAttr` together, product ids shorter than 8 digits or an explicit port.
- `marketplace_rule_matched` multiplicity (TD-11) is not asserted.

## Performance Concerns

- Off-list redirect pages are downloaded within the existing limits and then dropped (TD-6): the only real cost added.
- `_lookup_rule`/`get_rule` repeated per request with per-call lazy imports (TD-10, TD-11): microseconds.
- `_is_challenge` scans the whole lowercased body for three more signatures: bounded by the response size limit.
- `_drop_list_prices` and `_offers_price_is_ambiguous` traverse the offers tree; both are bounded (depth 16, 200 nodes),
  run only for strict-pricing hosts.

## Privacy / Observability

### TD-16 `metadata_extraction_completed` logs the parsed price at INFO for every store, AliExpress included (priority: Medium) - NON-BLOCKER (existing, not re-created)

`parser.py` (about lines 878-879) still logs `price` (and `has_price`) at INFO for every extraction, so an AliExpress
price is written to INFO logs. The new events of this task (`item_preview_non_product_link`,
`item_preview_redirect_rejected`, `strict_price_dropped`, `strict_list_price_ignored`, `marketplace_url_cleaned`) log
domains, reason enums and parameter NAMES only, no values, no URLs, no product ids (checked in the diff and by the
Step 6 caplog tests). Ticketed: **WISHENKA-448**.

## Follow-up Tasks

All items are NON-BLOCKER for closing WISHENKA-411. Jira links for NEW items are intentionally empty (the orchestrator
creates them). Items marked "existing, not re-created" already have a ticket from WISHENKA-410. TD-14 is a Step 8
follow-through, not a debt ticket.

| ID | Item | Priority | Classification | Jira |
| -- | ---- | -------- | -------------- | ---- |
| TD-14 | Step 8: document AliExpress in `doc/dev/items.md` (otherwise DoD 5 gap); STEP-8 ITEM, no Jira ticket | High | NON-BLOCKER for Step 7 (required in Step 8) | not a ticket |
| TD-3 | Capture and validate real AliExpress responses; replace synthetic cassettes; per-host UA/Accept-Language profile | High | NON-BLOCKER (accepted, open) | [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445) (existing, not re-created) |
| TD-5 | Canonical host `www.aliexpress.com` vs `.ru` catalog/currency/identity: verify on real data, decide per-family canonicalization | High | NON-BLOCKER (requirement-mandated, real risk) | [WISHENKA-454](https://pypost.atlassian.net/browse/WISHENKA-454) |
| TD-1 | Verify `_____tmd_____`, `x5secdata`, `baxia-dialog` on real responses; prefer structural challenge detection | Medium | NON-BLOCKER (accepted residual risk) | [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455) |
| TD-4 | Embedded-JSON/markup fallback for AliExpress after real data; guard generic `<title>` junk for product rules | Medium | NON-BLOCKER (accepted decision) | [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456) |
| TD-6 | Reject off-list redirect per hop in the fetcher (do not read the body); source store name on the error branch | Medium | NON-BLOCKER (accepted) | [WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457) |
| TD-7 | Extend strict price/currency policy to other stores (replace `$`/`¥` guess and first-offer pick) | Medium | NON-BLOCKER (accepted) | [WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458) |
| TD-8 | Uniform "empty currency" on degraded DTOs; form must not preselect `DEFAULT_CURRENCY`; document `currency: null` | Medium | NON-BLOCKER (accepted deviation) | [WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459) |
| TD-9 | AliExpress `skuAttr`, short "Share" links, other non-canonical forms and id lengths | Medium | NON-BLOCKER (accepted) | [WISHENKA-460](https://pypost.atlassian.net/browse/WISHENKA-460) |
| TD-2 | Specific anti-bot signature matching (`waf`, `turnstile`, `access denied`) | Medium | NON-BLOCKER (accepted residual risk) | [WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444) (existing, not re-created) |
| TD-10 | Break parser<->marketplaces cycle (this task added a third lazy import `_lookup_rule`), remove store-specific branches | Medium | NON-BLOCKER | [WISHENKA-450](https://pypost.atlassian.net/browse/WISHENKA-450) (existing, not re-created) |
| TD-16 | Stop logging the price at INFO in `metadata_extraction_completed` (applies to all stores incl. AliExpress) | Medium | NON-BLOCKER (pre-existing) | [WISHENKA-448](https://pypost.atlassian.net/browse/WISHENKA-448) (existing, not re-created) |
| TD-11 | Resolve the marketplace rule once per request (this task added a `get_rule` call in the service) | Low | NON-BLOCKER | [WISHENKA-451](https://pypost.atlassian.net/browse/WISHENKA-451) (existing, not re-created) |
| TD-12 | Move AliExpress/price-policy allowlists, regexes, signatures to configuration | Low | NON-BLOCKER | [WISHENKA-452](https://pypost.atlassian.net/browse/WISHENKA-452) (existing, not re-created) |
| TD-13 | Cassette tooling should use `MarketplaceRegistry.clean_url` (needed for TD-3 recording) | Low | NON-BLOCKER | [WISHENKA-453](https://pypost.atlassian.net/browse/WISHENKA-453) (existing, not re-created) |
| TD-15 | AliExpress test gaps (cache path, redirect + 403, junk title, token false positive, id/port edges) | Low | NON-BLOCKER | [WISHENKA-461](https://pypost.atlassian.net/browse/WISHENKA-461) |

Not mapped: WISHENKA-446 (Amazon non-canonical forms; the AliExpress analogue is the different item TD-9, NEW),
WISHENKA-447 (Amazon test gaps; AliExpress gaps are TD-15, NEW), WISHENKA-449 (parameterized Amazon rule; no AliExpress
analogue needed).

No pre-existing test failures were found during the run (`tests/test_aliexpress_support.py`: 232 passed; the full
`make test` result of Step 6 is 3448 passed, 2 skipped).
