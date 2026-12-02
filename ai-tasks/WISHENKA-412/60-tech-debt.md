# WISHENKA-412: Technical Debt Analysis

Scope: `git diff` of `wishenka/items/marketplaces.py` (`TemuRule`, `_TEMU_*`, registration in `_BUILTIN_RULES`),
`tests/test_temu_support.py` and the cassettes `temu_product.yaml` / `temu_antibot.yaml`, checked against
`10-requirements.md`, `20-architecture.md`, `40-code-cleanup.md`, `50-observability.md`. The siblings
`ai-tasks/WISHENKA-411/60-tech-debt.md` (format, already-ticketed debt) and `ai-tasks/WISHENKA-410/60-tech-debt.md` were
used as reference. No production code, tests or `doc/dev` were changed in this step. All probes below are offline
`.venv/bin/python` calls on synthetic strings (no network).

Classification: **BLOCKER** = broken, incomplete or unsafe relative to the acceptance criteria (DoD) of this task;
**NON-BLOCKER** = deferred improvement. Jira fields for NEW items are left empty for the orchestrator; items that
duplicate debt already ticketed carry the existing key and are marked "existing, not re-created".

## Blocker Review

**Amendment (blocker fix TD-1).** The independent blocker review returned BLOCKED on TD-1: the old canonicalizer rewrote every link to an unverified empty-slug form that is both fetched and stored. Fixed by design (i): the user's own path form and slug are kept, only tracking is stripped (see TD-1 and `20-architecture.md`). The DoD 1 text below describes the pre-fix form where it says `-g-<id>.html`; the current rule is the kept slug / kept `goods.html?goods_id=` form.

Original result: No BLOCKER found. Each DoD item was checked independently against the code:

- **DoD 1 (recognition, cleaning): met.** `TemuRule.matches_host` accepts exactly `temu.com` / `www.temu.com`
  (probed: `xn--temu-abc.com`, a Cyrillic-`е` lookalike host and `www.temu.com.` (trailing dot) are not matched; `m.`
  and share hosts are out of scope by DoD). Slug form `/<slug>-g-<id>.html`, `goods.html?goods_id=<id>` and optional
  locale all give the kept form (`https://www.temu.com/<slug>-g-<id>.html[?sku_id=<n>]` or `https://www.temu.com/goods.html?goods_id=<id>[&sku_id=<n>]`, after the blocker fix; originally an empty-slug rewrite): `uk-en`, `us-en`, `pt-br` prefixes, `skU_id=5`,
  duplicate `sku_id` (first wins), a conflicting second `goods_id` (dropped), fragment, `:443` and upper-case host are
  all handled; idempotent (`clean(clean(x)) == clean(x)` checked). Non-product links fall back to the generic
  cleaner and the service skips the network (`not_a_product_link`). Caveats, not DoD failures: the whole canonical
  form and variant key are unverified third-party assumptions (TD-1), locales outside the regex shapes degrade
  (TD-3).
- **DoD 2 (extraction): met for parsed pages, with the same accepted deviation as 411.** `strict_pricing=True`
  empties BOTH price and currency for ranges, several offers, list/strikethrough prices and ambiguous currency (tests
  sections 13, 11). On degraded DTOs (anti-bot, non-product link, off-product redirect) `currency` keeps the schema
  default `RUB` with `price is None`, and the form falls back to `DEFAULT_CURRENCY` (pinned by
  `test_degraded_redirect_dto_has_no_price_and_default_currency`); this is the already ticketed WISHENKA-459, no new
  gap, number-without-currency is never shown.
- **DoD 3 (resilience, safety): met.** Fetcher/SSRF/limits untouched (diff only `marketplaces.py`). Redirects: SSRF
  checked per hop (loopback and 169.254.169.254 tests), identity check degrades to `redirected_off_product` with the
  clean source URL and store "Temu". 403/503 paths degrade. Real responses could not be obtained and this is recorded
  (TD-1, TD-5), which DoD 3 explicitly allows.
- **DoD 4 (compatibility): met.** `TemuRule` is last in `_BUILTIN_RULES`; AmazonEsRule/AliExpressRule untouched; other
  stores and other Temu hosts have guard tests (sections 2, 24). Step 6 full `make test`: 3721 passed, 2 skipped,
  0 failed; `make analyze` clean. No pre-existing failures were found.
- **DoD 5 (tests and docs): tests met, documentation pending.** `tests/test_temu_support.py` is offline (per-host DNS
  stub with loopback meta-test), has module-level `pytest.mark.timeout(15)` (no missing-timeout blocker) and covers
  link forms, strict pricing, redirects (incl. cache path via `PreviewCache`), anti-bot, guards, caplog. **Documentation
  gap**: `doc/dev/items.md` has no Temu mention (verified with grep). This is the explicit work of Step 8, recorded as
  TD-13 "required in Step 8"; if Step 8 skips it, DoD 5 is not met and that WOULD be a BLOCKER for closing.
- **Finding (e) (committed AliExpress/Amazon.es canonicalizer flaws): NOT a blocker for WISHENKA-412.** See TD-10 for
  exact inputs/outputs and the reasoning; a separate Debt ticket is recommended.

## Shortcuts Taken

### TD-1 Unverified assumptions: `sku_id` variant key, locale-segment shape, `goods.html?goods_id=` form; slug variants do not collapse (priority: Medium) - NON-BLOCKER (empty-slug dead-link risk RESOLVED by design change; NEW Temu item)

**Resolved (blocker fix).** The original risk was that `TemuRule.clean_url` rewrote EVERY product link to the unverified `https://www.temu.com/-g-<id>.html` (empty slug, locale dropped, `goods.html` folded into the path) and that exact string is both fetched and stored as the wish link (`service.py`: `target_url = MarketplaceRegistry.clean_url(raw_link)`). If Temu did not serve the empty-slug form, every Temu wish would have a stored dead link, a regression against leaving the user's link alone and a violation of Jira criterion 1. Design (i) removes it: the user's own working path (slug and `goods.html` form) is kept; only the locale segment, host/scheme case, fragment, port, `;params`, trailing slash and tracking parameters are normalized. The stored/fetched URL is therefore a link the user already had, minus tracking, and never an unverified shape. A slug is kept only if it passes a conservative alphabet check (`[A-Za-z0-9_.~%-]{0,200}`, no `..`, valid `%XX` escapes decoding to UTF-8 with only unreserved ASCII); otherwise the link is not a product link and gets generic cleaning.

**Remaining unverified assumptions (third-party scraper docs only, no live request was made):**

- `sku_id` (alias `skuId`) as the variant key. If it is wrong, the variant is silently lost and the page shows the default offer, so the price may belong to another variant (the one failure that does not degrade to manual entry; strict mode empties the price only when the page itself is ambiguous).
- The locale segment shape `[a-z]{2}(-[a-z]{2,3})?/` (links with other shapes degrade, TD-3). Dropping the locale assumes Temu resolves the no-locale path for all regions (region/currency come from IP/cookies).
- The `goods.html?goods_id=<id>` form: kept as is, so it is at worst as (non-)working as the user's own link, but it is not confirmed to be a real product URL shape; if it is not, such links are simply never produced by users.
- Redirect behavior: a redirect to the same id (any allowed form, any slug) is followed; to anything else it degrades to `redirected_off_product`. `200 OK` anti-bot pages: see TD-2.

**Known limitation (accepted narrowing of "one canonical form").** Different slugs for the same id (`/aaa-g-<id>.html`, `/bbb-g-<id>.html`) stay different strings: a slug is cosmetic page text, not region/language, and we cannot know which slug Temu treats as canonical. Locale variants of the same slug DO collapse (`/es/foo-g-1.html` equals `/foo-g-1.html`), as do both hosts, noise and trailing slash. Identity is id-based (`product_identity`), so redirect checks and any identity-based comparison are unaffected; only string-equality deduplication of wishes sees slug variants as different. The empty-slug and slug forms of one id likewise stay different.

**Cost / trade-off of the discarded alternatives.** (ii) keep the empty-slug rewrite and accept the risk: one canonical string per id, but the stored link of every Temu wish is a guess (unbounded blast radius). (iii) store the user's link and fetch the canonical one: needs changes to `service.py`/shared code (out of scope and against the "shared code unchanged" decision). (iv) drop normalization and use only generic cleaning: no tracking removal (`_x_sessn_id`, `refer_page_*` stay in the stored link), fails criterion 1. The chosen (i) costs the slug-variant narrowing above and keeps the remaining assumptions, but introduces no new unverified URL shape.

**Manual live check before release is still recommended** (outside CI, real browser or captured response): confirm that a slug link keeps working after cleaning, that `sku_id` selects the variant, and that `goods.html?goods_id=<id>` resolves. Related to WISHENKA-445 (real-response capture) but distinct: 445 is about fixtures/headers, this is about the correctness of the assumptions.

### TD-2 No Temu-specific anti-bot signatures; a 200-OK protection page without known tokens and without redirect is not recognized (priority: Medium) - NON-BLOCKER (accepted decision; maps to existing WISHENKA-455 / 456 / 444, no NEW Temu item)

Verified: `CHALLENGE_SIGNATURES` is unchanged (asserted by test section 21), so Temu adds NO signatures. Only the
generic tokens fire (`turnstile`, `access denied`, `waf`, ...; tests cover `access denied` / `turnstile` on 200 OK and a
403 cassette). A 200-OK page with different wording and no redirect is treated as a normal page. Offline probe of
`HtmlMetadataExtractor.extract` with base `https://www.temu.com/-g-601099512345678.html`:

| body title | title | price / currency | store | is_fallback |
| ---------- | ----- | ---------------- | ----- | ----------- |
| `Temu \| Explore the Latest Clothing, ...` (shell) | that text | None / None | Temu | False |
| `Security Check` | `Security Check` | None / None | Temu | False |
| `Captcha Interception` | `Captcha Interception` | None / None | Temu | False |

i.e. the card gets the junk title as a real title with the correct store and EMPTY price/currency, no image. This is
the same junk-title path as AliExpress TD-4 (raw `<title>` fallback is suppressed only for Amazon). No wrong price is
possible (strict mode, no structured data); the author sees and can edit the title. Relation to existing tickets:
WISHENKA-455 ("unverified anti-bot signatures", AliExpress) is about tokens that WERE added without confirmation; Temu
added none, so nothing in Temu is "unverified signatures". A NEW Temu item is NOT warranted: the junk-title consequence
is **WISHENKA-456** (applies to Temu too), the broad `waf`/`turnstile` false-positive exposure is **WISHENKA-444**, and
the real-response capture of Temu challenge markup belongs to the work of TD-1/**WISHENKA-445**. Recommendation to the
orchestrator: add a one-line comment to 455, 456 and 444 that Temu is in scope (no new ticket). If real capture (TD-1)
reveals stable Temu challenge markers, a new signature task will follow from that data.

### TD-3 Locale prefixes and URL shapes outside the accepted regexes degrade to manual entry (priority: Low) - NON-BLOCKER (accepted, NEW Temu item)

Probed: `/zh-hans/x-g-<id>.html` and `/zh-Hans-CN/x-g-<id>.html` return the link unchanged (generic cleaner), identity
`None`, so the service skips the network (`not_a_product_link`) and the card is manual with the generic-cleaned
link (tracking params dropped by the generic rules only, no canonicalization, no `store_name` change). Same for a
second path segment before the slug (`/us/x/y-g-<id>.html`), `...html.html`, and the FQDN host `www.temu.com.`
(not in `_TEMU_HOSTS`). `uk-en`, `us-en`, `pt-br` work. Whether real Temu uses 3-letter languages, script subtags or
numeric region codes is unknown (TD-1). Failure mode is the specified safe degradation; the cost is a missing
auto-fill and a non-canonical stored link, not a wrong product. Follow-up: decide the accepted shape from real links,
possibly accept any single `[a-z0-9-]{2,12}` segment.

### TD-4 No markup / embedded-JSON fallback; generic `<title>` accepted as a junk title (priority: Medium) - NON-BLOCKER (existing, not re-created)

Same decision and consequence as AliExpress: Temu uses only the generic cascade (JSON-LD, OG, Microdata, `<title>`);
a page that renders data only via embedded application JSON gives an empty or partial card, and a shell/protection
page yields a junk title (probe table in TD-2). Ticketed: **WISHENKA-456** (applies to Temu too).

### TD-5 Off-list redirect target is fetched, then discarded; 403 after a redirect skips the identity check (priority: Medium) - NON-BLOCKER (existing, not re-created)

Behavior identical to AliExpress (`fetcher.py` reads the whole redirect chain, the service compares
`product_identity(response_url)` afterwards; the `HTTPStatusError` branch does not run the identity check and
labels the store from the response URL). Applies to Temu; after the TD-1 fix the stored/fetched URL is the user's own path, so redirects are no more likely than for any other store.
Ticketed: **WISHENKA-457** (applies to Temu too).

### TD-6 Strict pricing only for AliExpress and now Temu; other stores keep the `$`/`¥` guess and first-offer pick (priority: Medium) - NON-BLOCKER (existing, not re-created)

`strict_pricing=True` is now set by two rules (`AliExpressRule`, `TemuRule`); Ozon, Wildberries, Yandex Market, Avito,
Megamarket, Amazon.es still use the permissive logic. DoD 4 forbids changing them here, so it is not a defect of this
task, but the inconsistency is now two stores against six. Ticketed: **WISHENKA-458** (update its text: "AliExpress and
Temu").

### TD-7 Currency `None` vs default currency on degraded DTOs and in the form (priority: Medium) - NON-BLOCKER (existing, not re-created)

Temu inherits the 411 behavior: parsed pages with unknown currency give `None`, degraded DTOs keep `RUB`, the hidden
form field uses `preview.currency or DEFAULT_CURRENCY`. Nothing new for Temu (test pins it). Ticketed: **WISHENKA-459**.

## Code Quality Issues

### TD-8 Rule boilerplate is now triplicated across AmazonEsRule, AliExpressRule and TemuRule (priority: Low) - NON-BLOCKER (NEW)

Verified by reading the three classes: `matches` (the identical `lower().strip()`, `www.` strip, membership check),
`matches_host` (identical raw-host membership), the variant loop in `clean_url` (first valid variant value wins, rest
goes to `removed`), `urlunsplit` assembly, and the `marketplace_url_cleaned` log block (identical shape, only
`url_domain` and the message differ) exist in three copies; Temu adds a fourth set of module constants. In addition,
`clean_url` parses the query again after `_identify` already parsed it (`urlsplit`/`parse_qsl` twice), and per request
the rule is reached through `clean_url` -> `get_rule` -> `product_identity` (more `_identify` runs, see
WISHENKA-451). Cheap follow-up: a helper on `BaseMarketplaceRule` (host-set match, canonical-URL builder with
`variant_keys`/`value_re`, one log helper) and a single parse returning (id, query). The review of 411 and 412 also
showed that the same defect had to be fixed in each copy separately (TD-9 below), which is the practical cost of the
duplication.

### TD-9 Parser <-> marketplaces lazy imports and store-specific branches (priority: Medium) - NON-BLOCKER (existing, not re-created)

Temu adds no new lazy import (the 411 `_lookup_rule` serves it), but it now depends on the same swallowed
`ImportError` that would silently disable strict pricing. Ticketed: **WISHENKA-450**.

### TD-10 Input validation defects in the COMMITTED AliExpressRule (411) and AmazonEsRule (410) canonicalizers, fixed only in TemuRule (priority: Medium) - NON-BLOCKER for WISHENKA-412 (NEW; recommend a separate Debt ticket, not a fix inside 412)

Verified with read-only offline probes (`marketplaces.py` committed state of both rules; the Step 4 fix touched only
TemuRule). Exact results (input -> `clean_url` output / `product_identity`):

AliExpressRule (`_ALIEXPRESS_PRODUCT_PATH_RE` uses `\d` and `$`; `_ALIEXPRESS_VARIANT_VALUE_RE = ^\d{1,20}$` with `.match`):

- `https://www.aliexpress.com/item/1005001234567890.html?sku_id=123%0A` -> `https://www.aliexpress.com/item/1005001234567890.html?sku_id=123%0A`
  (a decoded trailing newline passes `$`; the canonical stored/fetched link ends with `?sku_id=123%0A`).
- `...html?sku_id=%D9%A1%D9%A2%D9%A3` (Arabic-Indic) -> `...html?sku_id=%D9%A1%D9%A2%D9%A3`; the same with fullwidth
  `%EF%BC%91%EF%BC%92%EF%BC%93` -> kept as is; raw `?sku_id=<U+0665>` -> `...?sku_id=%D9%A5`.
- Path with RAW (unencoded) non-ASCII digits: `/item/<U+0661 U+0660 U+0660 U+0665 U+0660 U+0660 U+0661 U+0662 U+0663 U+0664 U+0665 U+0666 U+0667>.html`
  -> `product_identity` returns that Arabic-Indic string as the "product id" and `clean_url` emits it in the canonical
  path; the fullwidth variant (+ `sku_id=<U+FF15>`) -> same, the sku is encoded as `%EF%BC%95`.
- The same digits PERCENT-ENCODED in the path (`/item/%D9%A1%D9%A0...html`) are NOT affected (identity `None`: the regex
  sees the percent text, not the digits). A trailing newline in the PATH (`...html%0A`) is NOT affected (identity `None`).
  So the path flaw needs a raw non-ASCII URL, the sku flaw works with the percent-encoded forms too.

AmazonEsRule (`th`/`psc` values and ASIN):

- `th`/`psc` values are NOT validated at all (`variant[key] = val`): `th=1%0A` -> `...?th=1%0A`;
  `th=%D9%A1&psc=%EF%BC%91` -> kept; `psc=1%0A` -> `?th=1&psc=1%0A`; `th=2&psc=1` (any digit); a 3000-digit `th` value
  passes unchanged (a 3000-digit value gives a 3039-character canonical URL; no length bound). So any string up to the URL length limit
  reaches the canonical link, not just digits.
- ASIN: `_AMAZON_PRODUCT_PATH_RE` is `IGNORECASE` with `[A-Za-z0-9]`; Python's Unicode case folding makes `[A-Z]` match
  the Kelvin sign U+212A: `/dp/B08N5WRWN<U+212A>` -> canonical `https://www.amazon.es/dp/B08N5WRWN<U+212A>` (last
  code point 0x212a, verified with `ord`). The path with `%0A` after the ASIN is left unmatched/generic.
- (TemuRule is affected by none of these: its output is assembled only from `[0-9]` ids and fullmatch-validated sku
  values; Kelvin/long-s only widen what is MATCHED in the locale/`goods` literals, never what is emitted. Probed:
  `/<U+212A><U+212A>/x-g-<id>.html` -> canonical ASCII link.)

Impact assessment: the host is always fixed (`www.aliexpress.com` / `www.amazon.es`), query values go through
`urlencode` (a newline becomes `%0A`, no header or host injection), SSRF validation/limits are unchanged, and the
effect is confined to the stored wish link and the fetch URL of the user who typed the link. Consequences are:
a stored/fetched link that is not canonical, a non-ASCII "product id" cached/compared as an identity, a variant value
that the store will ignore or reject (404 or default offer, so possibly a wrong-variant price), and violation of
the idempotence/ASCII invariants that DoD 1 of both tasks states. This is a real input-validation defect in a
security-adjacent canonicalizer reachable by user input, but not a vulnerability that crosses a trust boundary found in
this analysis. Why it is NOT a blocker for 412: it is committed code of two other tasks (WISHENKA-410/411), no DoD
item of 412 depends on it, the 412 diff is correct, and mixing a behavior change of two committed rules into the
Temu commit would hide it from review and risks the neighbours' tests (they pin current behavior) without need.
Recommendation: a SEPARATE NEW Debt ticket, priority Medium, to be done soon (it is a few lines): spell digit classes
`[0-9]`, anchor with `\Z` / use `fullmatch` for path, sku value and AliExpress path; validate Amazon `th`/`psc`
against `[01]` (or `[0-9]{1,2}`) with `fullmatch` and drop otherwise; build the ASIN match ASCII-only (`re.ASCII` or
remove `IGNORECASE` from the character class); add regression tests mirroring section 27 of
`tests/test_temu_support.py`. Optional, cheap: share one helper (TD-8) so the fix lands once.

### TD-11 Hard-coded Temu allowlists and regexes (priority: Low) - NON-BLOCKER (existing, not re-created)

`marketplaces.py`: `_TEMU_HOSTS`, `_TEMU_LOCALE`, `_TEMU_SLUG_PATH_RE`, `_TEMU_GOODS_PATH_RE`, `_TEMU_GOODS_ID_RE`,
`_TEMU_VARIANT_KEYS`, `_TEMU_VARIANT_VALUE_RE`, `_TEMU_SLUG_RE`, `_TEMU_SLUG_MAX_LEN`, the `domains` tuple and the canonical host/path template. Always-on in
`_BUILTIN_RULES`, not configurable through the external rules file. Ticketed: **WISHENKA-452**; move together with the
Amazon/AliExpress constants.

### TD-12 Cassette tooling uses the generic `clean_url` (priority: Low) - NON-BLOCKER (existing, not re-created)

The two Temu cassettes use the URIs that the canonicalizer builds from their dirty test inputs, so tests pass; recording a real cassette from a dirty Temu link (needed
for TD-1) would produce a key that the service never requests. Ticketed: **WISHENKA-453**.

## Missing Tests

### TD-13 Documentation for Step 8 (priority: High for Step 8) - NON-BLOCKER for Step 7, required in Step 8 (Step 8 follow-through, NOT a Jira debt ticket)

`doc/dev/items.md` has no Temu mention (verified: grep finds none). Step 8 must document: the supported store list;
`TemuRule` (two exact hosts, other subdomains, share/short links and regional domains explicitly out); the canonical
forms (kept slug `https://www.temu.com/<slug>-g-<id>.html[?sku_id=<n>]` and kept `https://www.temu.com/goods.html?goods_id=<id>[&sku_id=<n>]`, locale dropped, safe-slug rule, different slugs not collapsed), accepted input forms (slug, `goods.html?goods_id=`, optional
locale `[a-z]{2}(-[a-z]{2,3})?`), `sku_id`/`skuId` as the variant key, ASCII-only digits; non-product links
(`not_a_product_link`) and redirect identity check (`redirected_off_product`); strict pricing (price AND currency
empty when ambiguous, list prices ignored) and `currency: null`; that Temu adds no `CHALLENGE_SIGNATURES`; the log
events (`marketplace_url_cleaned` with `url_domain="temu"`, `item_preview_non_product_link`,
`item_preview_redirect_rejected`, `strict_price_dropped`, `strict_list_price_ignored`); and the known limitations
TD-1 (unverified `sku_id` key, locale shape and `goods.html` form; slug variants not collapsed), TD-2, TD-3, TD-4, TD-5, TD-7. If Step 8 skips this,
DoD 5 becomes an open gap (BLOCKER for closing). Orchestrator: do not create a Jira ticket for this item.

### TD-14 Test gaps (Temu) (priority: Low) - NON-BLOCKER (existing, not re-created: same set as WISHENKA-461; Temu analog is not different enough for a new ticket)

- No real Temu response in any test (TD-1); both cassettes are synthetic.
- No test for a 200-OK page with a shell/unknown-wording protection title (the junk-title result of TD-2 is not
  pinned; the 200 test uses only the known tokens `access denied` / `turnstile`).
- No test for a redirect followed by 403/429/503 (TD-5) and none for a chain of several allowed hops.
- No test pins the unaccepted locale shapes (`zh-hans`, `zh-Hans-CN`, nested segments, trailing-dot host; TD-3), nor the
  IDN/lookalike hosts (verified manually here: not matched).
- Different from AliExpress: the preview cache path IS tested (`_cached_service`), and ASCII/newline strictness has
  regression tests (section 27); those two 461 items do not carry over.
- Tests for committed AliExpress/Amazon digit/newline strictness do not exist (part of TD-10).
Suggest a comment on **WISHENKA-461** that the Temu analog is the same list.

## Performance Concerns

- Off-list redirect pages are downloaded within the existing limits and then dropped (TD-5): the only real cost.
- `_identify` runs several times per request (`clean_url`, `get_rule`/`product_identity` in the service, the redirect
  check) and parses the query twice per `clean_url`; microseconds, no unbounded regex (all patterns are anchored
  and linear; no ReDoS found: a 80 KB path of repeated `-g-1` is cleaned in under 1 ms, the quantifiers do not nest).
- `strict_pricing` traversal is bounded (depth 16, 200 nodes), inherited from 411.

## Privacy / Observability

### TD-15 `metadata_extraction_completed` logs the parsed price at INFO for every store, Temu included (priority: Medium) - NON-BLOCKER (existing, not re-created)

`parser.py` still logs `price` / `has_price` at INFO for every extraction, so a Temu price is written to INFO logs.
The Temu-related events (`marketplace_url_cleaned`, `item_preview_non_product_link`, `item_preview_redirect_rejected`,
`strict_*`) log domains, reason enums and parameter NAMES only (verified in Step 6 and by 14 caplog tests; the
`url_domain` literal for the cleaned event is `temu`). Ticketed: **WISHENKA-448**.

## Follow-up Tasks

All items are NON-BLOCKER for closing WISHENKA-412. Jira links for NEW items are intentionally empty (the orchestrator
creates them). Items marked "existing, not re-created" already have a ticket. TD-13 is a Step 8 follow-through, not a
debt ticket. WISHENKA-446 (Amazon non-canonical forms), 447 (Amazon test gaps), 449 (parameterized Amazon rule), 454
(AliExpress `.com`/`.ru` canonical host) and 460 (AliExpress `skuAttr`/short links) were checked and are NOT the same
item as any Temu issue; the Temu analogues are the NEW items TD-1 and TD-3.

| ID | Item | Priority | Classification | Jira |
| -- | ---- | -------- | -------------- | ---- |
| TD-13 | Step 8: document Temu in `doc/dev/items.md` (otherwise DoD 5 gap); STEP-8 ITEM, no Jira ticket | High | NON-BLOCKER for Step 7 (required in Step 8) | not a ticket |
| TD-1 | Empty-slug dead-link risk RESOLVED (user slug / `goods.html` form kept, safe-slug check). Remaining: verify `sku_id` variant key, locale shape and `goods.html?goods_id=` against live Temu before release; known limitation: different slugs of one id do not collapse | Medium | NON-BLOCKER (blocker resolved by design change; residual unverified assumptions) | [WISHENKA-463](https://pypost.atlassian.net/browse/WISHENKA-463) |
| TD-10 | Input validation of committed canonicalizers: AliExpress `\d`/`$` (non-ASCII digits, `%0A` in `sku_id`), Amazon.es `th`/`psc` unvalidated and Kelvin-sign ASIN; use `[0-9]`, `fullmatch`/`\Z`, ASCII-only matching; add regression tests | Medium | NON-BLOCKER for 412 (committed code of 410/411) | [WISHENKA-462](https://pypost.atlassian.net/browse/WISHENKA-462) |
| TD-3 | Temu locale prefixes and URL shapes outside the accepted regexes (`zh-hans`, nested segments, FQDN host) degrade to manual entry; decide accepted shapes from real links | Low | NON-BLOCKER (accepted) | [WISHENKA-464](https://pypost.atlassian.net/browse/WISHENKA-464) |
| TD-8 | Share boilerplate (`matches`, `matches_host`, variant loop, `marketplace_url_cleaned` log, double query parse) via a helper on `BaseMarketplaceRule` across Amazon.es/AliExpress/Temu | Low | NON-BLOCKER | [WISHENKA-465](https://pypost.atlassian.net/browse/WISHENKA-465) |
| TD-2 | Temu adds no anti-bot signatures; 200-OK protection page without known tokens gives a junk title; relates to 455 (AliExpress-only tokens), 456, 444; no NEW Temu ticket | Medium | NON-BLOCKER (accepted decision) | [WISHENKA-455](https://pypost.atlassian.net/browse/WISHENKA-455) / [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456) / [WISHENKA-444](https://pypost.atlassian.net/browse/WISHENKA-444) (existing, not re-created) |
| TD-4 | No markup/embedded-JSON fallback; junk shell `<title>` accepted (applies to Temu too) | Medium | NON-BLOCKER (accepted decision) | [WISHENKA-456](https://pypost.atlassian.net/browse/WISHENKA-456) (existing, not re-created) |
| TD-5 | Off-list redirect fetched then discarded; 403 after redirect skips identity check (applies to Temu too) | Medium | NON-BLOCKER (accepted) | [WISHENKA-457](https://pypost.atlassian.net/browse/WISHENKA-457) (existing, not re-created) |
| TD-6 | Strict price/currency policy only for AliExpress and Temu; extend to other stores | Medium | NON-BLOCKER (accepted) | [WISHENKA-458](https://pypost.atlassian.net/browse/WISHENKA-458) (existing, not re-created; text should say "and Temu") |
| TD-7 | Empty currency: `None` vs default `RUB` on degraded DTOs; form must not preselect `DEFAULT_CURRENCY` (applies) | Medium | NON-BLOCKER (accepted deviation) | [WISHENKA-459](https://pypost.atlassian.net/browse/WISHENKA-459) (existing, not re-created) |
| TD-9 | Break parser<->marketplaces cycle; remove store-specific branches (Temu relies on the same swallowed ImportError) | Medium | NON-BLOCKER | [WISHENKA-450](https://pypost.atlassian.net/browse/WISHENKA-450) (existing, not re-created) |
| TD-15 | Stop logging the price at INFO in `metadata_extraction_completed` (applies to Temu) | Medium | NON-BLOCKER (pre-existing) | [WISHENKA-448](https://pypost.atlassian.net/browse/WISHENKA-448) (existing, not re-created) |
| TD-14 | Temu test gaps = the AliExpress gap list (junk title, redirect + 403, locale shapes, no real response) | Low | NON-BLOCKER | [WISHENKA-461](https://pypost.atlassian.net/browse/WISHENKA-461) (existing, not re-created) |
| TD-11 | Move Temu allowlists/regexes to configuration (with Amazon/AliExpress ones) | Low | NON-BLOCKER | [WISHENKA-452](https://pypost.atlassian.net/browse/WISHENKA-452) (existing, not re-created) |
| TD-12 | Cassette tooling should use `MarketplaceRegistry.clean_url` (needed to record real Temu cassettes) | Low | NON-BLOCKER | [WISHENKA-453](https://pypost.atlassian.net/browse/WISHENKA-453) (existing, not re-created) |
| (rule resolved several times per request) | `get_rule` / `product_identity` / `_identify` repeated per request; covered in TD-8 | Low | NON-BLOCKER | [WISHENKA-451](https://pypost.atlassian.net/browse/WISHENKA-451) (existing, not re-created) |

No pre-existing test failures were found during the run (Step 6 recorded the full `make test`: 3721 passed, 2 skipped).
