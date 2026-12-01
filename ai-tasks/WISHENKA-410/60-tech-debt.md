# WISHENKA-410: Technical Debt Analysis

Scope: `git diff` of `wishenka/items/marketplaces.py`, `parser.py`, `service.py`, plus
`tests/test_amazon_es_support.py` and the two Amazon.es cassettes, checked against
`10-requirements.md`, `20-architecture.md`, `40-code-cleanup.md`, `50-observability.md`.

Classification: **BLOCKER** = broken, incomplete or unsafe relative to the acceptance criteria
(DoD) of this task; **NON-BLOCKER** = deferred improvement. Jira fields are left empty for the
orchestrator.

## Blocker Review

No BLOCKER found. Checked against the DoD:

- DoD 1 (recognition, cleaning): exact host match `amazon.es` / `www.amazon.es`, `/dp/`, `/gp/product/`,
  `/<name>/dp/` forms, allowlist canonicalization, `th`/`psc` variant kept, idempotent. Covered by tests.
- DoD 2 (extraction): fallback layer fills only empty fields; ambiguous or range price -> `None`;
  EUR default, a currency stated on the page wins. Covered by synthetic fixtures (see TD-2).
- DoD 3 (safety): fetch limits and SSRF code untouched; the Amazon.es signatures only extend
  `CHALLENGE_SIGNATURES`; the 503 and 200-OK captcha paths degrade to a fallback preview.
- DoD 4 (compatibility): the `service.py` switch to `MarketplaceRegistry.clean_url` is safe for other
  stores because no other rule overrides `clean_url` (all use the generic cleaner); `make test` is green
  (3216 passed, 2 skipped); `make analyze` is clean.
- DoD 5 (tests): tests are offline and carry a module-level `pytest.mark.timeout(15)` (no missing-timeout
  blocker). **Documentation gap**: `doc/dev/items.md` does not yet mention Amazon.es (supported stores,
  cleaning rules, anti-bot limitation). This is the explicit work of Step 8, not a Step 7 defect, but
  Step 8 MUST do it or DoD 5 is not met (see TD-9).

## Shortcuts Taken

### TD-1 `"waf"` substring in `CHALLENGE_SIGNATURES` (priority: Medium) - NON-BLOCKER (accepted residual risk)

`wishenka/items/service.py` line 48: `"waf"` is matched by `_is_challenge` as a bare substring of the
whole lowercased response body (`sig in lowered`). Any page containing "waffle", "wafer", "waf" in an
inline script or CSS class is flagged as an anti-bot challenge and the preview degrades to a fallback
(no extraction). Same applies to other broad entries (`"turnstile"`, `"access denied"`). Pre-existing,
not introduced by this task, but real Amazon.es product pages (waffle makers, wafers, scripts) can be
affected, so the user-visible effect is a manual-entry fallback instead of auto-fill; no wrong data and
no security effect. Accepted for this task because it degrades safely (DoD 3: no error shown, store and
clean link kept). Fix: match signatures with word boundaries or limit them to challenge-page markers
(short body, `<title>`, specific script names), and add a regression test with a normal page containing
"waffle".

### TD-2 Desktop-layout selectors, synthetic fixtures, no real-page validation (priority: High) - NON-BLOCKER (accepted, open)

`parser.py` Amazon fallback relies on desktop DOM assumptions: `#productTitle`, `#landingImage`
(`data-old-hires`/`src`), price containers `#corePrice_feature_div`,
`#corePriceDisplay_desktop_feature_div`, `#apex_desktop`, `span.a-price:not(.a-text-price) span.a-offscreen`,
`data-a-strike`. The cassettes `amazon_es_product.yaml` / `amazon_es_antibot.yaml` are synthetic: no real
Amazon.es response could be captured (anti-bot), so the selectors are unverified against production
markup (DoD 5 asks for "saved real responses"; the architecture records the synthetic fallback as
allowed). The shared fetcher sends an iPhone User-Agent and `Accept-Language: ru-RU` (`fetcher.py`
lines 44-48), so Amazon.es may serve the mobile layout and/or Russian-language/other-locale markup that
these desktop selectors do not match; in that case the fallback silently yields empty fields (safe
degradation, but reduced auto-fill value). Follow-up: capture a real Amazon.es response (e.g. manually,
outside CI) and replace/augment the cassettes; add mobile-layout selectors or choose a per-host header
profile (`Accept-Language: es-ES`); decide whether JSON-LD/`og:` are enough once real markup is seen.
Priority High because it determines whether the feature works in production at all, but it is not a
blocker because failure mode is the specified graceful degradation.

### TD-3 Other Amazon domains remain without rules (priority: Low) - NON-BLOCKER

`.fr`, `.it`, `.nl`, `.de`, `.co.uk`, `.com` etc. are explicitly out of scope (10-requirements.md) and keep
their previous behavior (generic tracking cleanup, no canonicalization, no EUR/store override, no
fallback selectors). `AmazonEsRule` hard-codes `_AMAZON_ES_HOSTS`, `_AMAZON_VARIANT_KEYS`, and
`"EUR"` in the parser, so a second domain needs generalization (host-to-currency table, rule factory
per TLD) rather than a copy. Follow-up: a separate task for other Amazon domains using a shared
parameterized Amazon rule.

### TD-4 Short links and non-canonical Amazon.es forms are not canonicalized (priority: Low) - NON-BLOCKER

`m.amazon.es` and other subdomains are out of scope (kept as-is). Also not handled: short links
(`amzn.eu`, `amzn.to`), legacy paths without `/dp/` or `/gp/product/` (`/gp/aw/d/<ASIN>`,
`/exec/obidos/ASIN/<ASIN>`), which fall back to the generic cleaner. Lowercase ASIN is kept as typed
(regex is case-insensitive, no upper-casing), so `/dp/b0abc...` and `/dp/B0ABC...` canonicalize to
different strings (DoD 1 "единый вид" holds for real, uppercase ASINs). Follow-up: normalize ASIN
case after confirming Amazon behaviour; decide on redirect resolution for short links (needs SSRF-safe
fetch).

### TD-5 Duplicated lazy-import try/except due to parser <-> marketplaces cycle (priority: Medium) - NON-BLOCKER

`parser.py` `derive_store_name` and `_is_amazon_es` each do
`from wishenka.items.marketplaces import ...` inside `try/except ImportError`. `marketplaces.py` imports
`extract_domain` from `parser.py`, so a top-level import is impossible. Consequences: duplicated
boilerplate; a swallowed `ImportError` would silently disable the Amazon store-name override or fallback
instead of failing loudly; per-call import lookup overhead; `parser.py` knows about a concrete rule class
(`AmazonEsRule`) and a rule marker attribute. Follow-up: move `extract_domain` (and any shared URL
helpers) to a neutral module (e.g. `wishenka/items/urls.py`) to break the cycle, import the registry at
module top, and replace `isinstance(..., AmazonEsRule)` with a capability on the rule (e.g. a
`fallback_extractor`/`default_currency` attribute) so the parser has no Amazon-specific branches.

## Code Quality Issues

### TD-6 `marketplace_rule_matched` fires several times per request; duplicated rule lookups (priority: Low) - NON-BLOCKER

One preview request resolves the same URL through `MarketplaceRegistry.get_rule` at least four times:
`service.py` `MarketplaceRegistry.clean_url`, `service.py` `derive_store_name` (via the registry),
`parser.py` `derive_store_name` (rule override check plus registry lookup) and `_is_amazon_es`; the
redirect-handling paths in `service.py` add more. Each lookup emits the DEBUG event
`marketplace_rule_matched`, so DEBUG logs are noisy and event-based counting is wrong (one request is
counted several times). Also `derive_store_name` in `parser.py` does two registry lookups for non-Amazon
hosts. Behaviour is correct; cost is trivial. Follow-up: resolve the rule once per request and pass it
down (or emit the event once in the service), or log the event only on first match.

### TD-7 `AmazonEsRule` hard-coded allowlists and regexes (priority: Low) - NON-BLOCKER

Hard-coded in `marketplaces.py`: `_AMAZON_ES_HOSTS`, `_AMAZON_PRODUCT_PATH_RE`, `_AMAZON_VARIANT_KEYS =
("th", "psc")`; in `parser.py`: `_AMAZON_PRICE_CONTAINERS`, `_AMAZON_PRICE_RANGE_RE`,
`_AMAZON_TITLE_PREFIX_RE`; and `"EUR"` in `HtmlMetadataExtractor`. The `th`/`psc` allowlist is verified
only for the variant selection known at Step 2; other parameters that select a variant (for example
`smid` seller choice, `language`, `tag` affiliate) are dropped on purpose and not covered by real-world
review. The built-in rule is also not configurable via the external rules file (`_BUILTIN_RULES` is
always-on by design). Follow-up: when a second Amazon domain or real data arrives, move these into
configuration/the parameterized rule from TD-3.

### TD-8 Inconsistent URL canonicalization in cassette tooling (priority: Low) - NON-BLOCKER

`wishenka/items/cassettes.py` (lines 144, 449, 457, 810) still uses the generic `clean_url`, while the
service now uses `MarketplaceRegistry.clean_url`. For Amazon.es the cassette recorder/matcher therefore
normalizes URLs differently from the fetcher (generic cleaning keeps `/ref=`-style paths and non-allowlisted
params). Tests pass because the cassette URLs are already canonical, but recording a real Amazon.es
cassette from a non-canonical link could produce a mismatched key. Follow-up: make cassettes use
`MarketplaceRegistry.clean_url`; relevant for TD-2 when real responses are recorded.

### TD-12 Amazon-specific branches inside the generic extractor (priority: Low) - NON-BLOCKER

`HtmlMetadataExtractor.extract` gained an `is_amazon` flag threaded through title fallback (`not is_amazon`
suppresses the raw `<title>`), currency default and the fallback layer; `_amazon_fallback` catches broad
`Exception` (logged as WARNING `amazon_fallback_skipped`, then all three fields are dropped, even ones that
were fine). Acceptable now; it grows linearly with each store. Same direction as TD-5.

## Missing Tests

### TD-9 Documentation for Step 8 (priority: High for Step 8) - NON-BLOCKER for Step 7, MUST be done in Step 8

`doc/dev/items.md` has no Amazon.es section (grep: no occurrences). Step 8 must document: supported store
list, `AmazonEsRule` cleaning rules (exact hosts, `/dp/<ASIN>`, `th`/`psc` allowlist, everything else
dropped), `store_name_overrides_page`, the Amazon fallback layer and ambiguous-price rule, EUR default,
the new `CHALLENGE_SIGNATURES` entries, `_BUILTIN_RULES` precedence over the external rules snapshot, and the
known limitations TD-1, TD-2, TD-3, TD-4. If Step 8 skips this, DoD 5 becomes an open gap (that would then
be a BLOCKER for closing the task).

### TD-10 Test gaps (priority: Low) - NON-BLOCKER

- No test with a real Amazon.es response (TD-2); fixtures are synthetic.
- No regression test for the `"waf"` false positive on a normal page (TD-1).
- No test for mobile layout / non-Spanish locale markup, or for `m.amazon.es` staying generic beyond the
  out-of-scope host cases already covered.
- Anti-bot detection for the new signatures is covered for one 503 cassette and one inline 200-OK variant;
  localized variants other than en/es are not covered.
- `marketplace_rule_matched` multiplicity (TD-6) is not asserted.

## Performance Concerns

- Rule resolution repeated per request (TD-6) and per-call lazy imports (TD-5): negligible, microseconds.
- `_is_challenge` lowercases and scans the whole body for every signature (now 4 more); pre-existing
  pattern, bounded by the response size limit, no change in fetch limits.
- `_amazon_price_text` does up to three CSS selector passes; only on Amazon.es and only when the generic
  cascade found no price.

## Privacy / Observability

### TD-11 `metadata_extraction_completed` logs the parsed price at INFO (priority: Medium) - NON-BLOCKER (pre-existing)

`parser.py` (around lines 736-748): the INFO event logs `price=%s` in the message and `extra["price"]`
(plus currency and `has_*` flags). Pre-existing for all stores, not introduced by this task; the new
Amazon events (`amazon_fallback_applied`, `amazon_price_ambiguous`) deliberately log no values (verified
by caplog tests scoped to those records). Result: every Amazon.es extraction (and every other store's)
writes a wish price to INFO logs, which conflicts with the non-functional requirement "do not disclose
sensitive link data in logs" only if price is treated as sensitive (a gift wishlist price is mild
personal data). Follow-up: log only `has_price` and `currency`, or move the price to DEBUG; adjust the
tests that assert the message.

## Follow-up Tasks

All items are NON-BLOCKER for closing WISHENKA-410. Jira keys are intentionally empty (the orchestrator creates them).

| ID | Item | Priority | Classification | Jira |
| -- | ---- | -------- | -------------- | ---- |
| TD-2 | Validate Amazon.es selectors on a real response; mobile layout and `es-ES` header profile; replace synthetic cassettes | High | NON-BLOCKER | [WISHENKA-445](https://pypost.atlassian.net/browse/WISHENKA-445) |
| TD-9 | Step 8: document Amazon.es in `doc/dev/items.md` (otherwise DoD 5 gap) | High | NON-BLOCKER for Step 7 (required in Step 8) | |
| TD-1 | Make anti-bot signature matching specific (`"waf"`, `"turnstile"`, `"access denied"`) with regression test | Medium | NON-BLOCKER (accepted residual risk) | [WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444) |
| TD-5 | Break parser<->marketplaces cycle; remove duplicated lazy imports and Amazon-specific branches | Medium | NON-BLOCKER | [WISHENKA-450](https://pypost.atlassian.net/browse/WISHENKA-450) |
| TD-11 | Stop logging price at INFO in `metadata_extraction_completed` | Medium | NON-BLOCKER (pre-existing) | [WISHENKA-448](https://pypost.atlassian.net/browse/WISHENKA-448) |
| TD-3 | Parameterized Amazon rule for other domains (.fr/.it/.nl/...) | Low | NON-BLOCKER (out of scope) | [WISHENKA-449](https://pypost.atlassian.net/browse/WISHENKA-449) |
| TD-4 | Short links, legacy paths, ASIN case normalization | Low | NON-BLOCKER | [WISHENKA-446](https://pypost.atlassian.net/browse/WISHENKA-446) |
| TD-6 | Resolve marketplace rule once per request; single `marketplace_rule_matched` event | Low | NON-BLOCKER | [WISHENKA-451](https://pypost.atlassian.net/browse/WISHENKA-451) |
| TD-7 | Move Amazon allowlists/regexes to configuration | Low | NON-BLOCKER | [WISHENKA-452](https://pypost.atlassian.net/browse/WISHENKA-452) |
| TD-8 | Cassette tooling should use `MarketplaceRegistry.clean_url` | Low | NON-BLOCKER | [WISHENKA-453](https://pypost.atlassian.net/browse/WISHENKA-453) |
| TD-10 | Add missing tests (waf false positive, mobile/locale markup, rule-match multiplicity) | Low | NON-BLOCKER | [WISHENKA-447](https://pypost.atlassian.net/browse/WISHENKA-447) |
| TD-12 | Reduce Amazon-specific branching in `HtmlMetadataExtractor` | Low | NON-BLOCKER | [WISHENKA-450](https://pypost.atlassian.net/browse/WISHENKA-450) |

No pre-existing test failures were found during the run (`make test`: 3216 passed, 2 skipped).
