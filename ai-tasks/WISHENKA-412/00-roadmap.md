# Roadmap: WISHENKA-412

## Task Metadata

- **Implementation language**: Python (existing `wishenka.items` subsystem)

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-412/00-roadmap.md`
  - `ai-tasks/WISHENKA-412/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-412/20-architecture.md`
  - [x] Amendment (blocker fix TD-1): canonical form changed from the unverified empty-slug rewrite `https://www.temu.com/-g-<id>.html` to design (i): keep the user's safe slug (locale dropped) and keep the `goods.html?goods_id=` form; safe-slug rule, collapse/non-collapse of slugs, discarded alternatives, assertions 27-28, risks and Q&A updated
  - [ ] Acceptance gate (re-review)
- [x] **STEP 3: Failing Repro Test**
  - [x] Amendment (blocker fix TD-1): every assertion pinning the old canonical (`CANON`, `CANON_SKU`, `preview.url`, cassette URIs, redirect/cache keys) re-derived from the new rules (`CANON_SLUG*`, `CANON_GOODS*`); `temu_product.yaml` URI -> `https://www.temu.com/x-g-601099512345678.html?sku_id=17592186044416`, `temu_antibot.yaml` URI -> `https://www.temu.com/slug-g-601099512345678.html`; new section 29 (safe slug, kept goods.html, idempotence, no empty-slug rewrite, service/cache/redirect wiring, 100k-char linear-time probes); no assertion removed; file now 392 tests (was 259 + 14 obs)
  - Test: `tests/test_temu_support.py` (246 test cases; offline, per-host DNS stub with loopback meta-test, `pytest.mark.timeout(15)`)
  - Fixtures (synthetic, hand-written, marked in header comment): `tests/cassettes/marketplaces/temu_product.yaml` (200, OG + JSON-LD 14.99 USD, not degraded, has title), `tests/cassettes/marketplaces/temu_antibot.yaml` (403)
  - Run: `make test PYTEST_ARGS="tests/test_temu_support.py"` -> exit 2, **182 failed, 64 passed** (stable on repeat run)
  - Neighbours green: `make test PYTEST_ARGS="tests/test_aliexpress_support.py tests/test_amazon_es_support.py tests/test_marketplace_cassettes.py tests/test_international_currency_parsing.py tests/test_preview_supported_routes.py"` -> 791 passed (incl. `--verify` over the new cassettes); `make analyze` clean (ruff, format, mypy)
  - Failure reasons (all = missing TemuRule): no rule (`get_rule is None`), store name `temu.com` instead of `Temu`, no canonicalization (dirty URL kept; inline/cassette requests for the canonical URL then hit `CassetteMissError`), price/currency guessed (`12.34`/`RUB`) instead of empty, no `not_a_product_link` / `redirected_off_product` degradation (live and cache path)
  - Real status per assertion (measured, differs from the architecture list):
    - RED: 1, 3, 4, 5, 7, 11 (ambiguous currency; other-store guesses are guards), 12, 14, 16, 18, 19 (positive controls, 5 negatives, 2 cache-path), 22, 23, 26; 6 red for dirty table inputs (fixed-point test for CANON/CANON_SKU is green); 8 red for `get_rule`/`product_identity` (generic-clean literals green); 9 red only for the `marketplace_url_cleaned` log test (no-raise/no-leak green); 13 red for AggregateOffer/list-differ, `ListPrice` and `StrikethroughPrice` cases and OG-blocked-by-JSON-LD (equal-price list and equal AggregateOffer are green); 15 red for 6 of 8 host/markup combos; 17 red for long share links; 21(a),(b),(c) red on `store_name`; 24 red for `_BUILTIN_RULES` ending with `TemuRule` and external rules file keeping Temu
    - GREEN today (guards): 2 (all out-of-scope host and literal checks), 10 (all 6 incl. JSON-LD 12.34 USD; item fully green, no new behavior), 15 guards (Ozon, `m.temu.com`, plus og:site_name="Temu" on in-scope hosts), 17 short `share.temu.com`, 20 (loopback and 169.254.169.254 redirects ssrf_blocked, stub meta-test), 21(d),(e), 24 other-store table (9 rows) and builtin order prefix, 25
  - Deviations: (1) item 15: `og:site_name="Temu"` is green today (page name equals the rule name), the other site names and `brand` are red; (2) item 20 also checks 169.254.169.254; (3) item 8 literal for generic clean: `spm` stays, only `utm_source` removed (measured); (4) cache-path tests insert a `CacheEntry` directly (no network, `store_name` unset in metadata so the red-then-green `Temu` comes from the rule); (5) tests for redirect/cassette with dirty input fail with `CassetteMissError` today (canonical URL not requested), which is the missing-canonicalization reason
- [x] **STEP 4: Development**
  - [x] Amendment (blocker fix TD-1): `TemuRule.clean_url` keeps the user's path form and safe slug (locale, fragment, port, `;params`, trailing slash and tracking dropped; `sku_id` kept) instead of rewriting to `/-g-<id>.html`; `goods.html?goods_id=` kept; unsafe slug (`[A-Za-z0-9_.~%-]{0,200}`, no `..`, strict `%XX`) => not a product link, generic cleaning; `product_identity` stays id-based; only `TemuRule`/`_TEMU_*` and two names in the `urllib.parse` import changed
  - [x] Verification (amendment): `tests/test_temu_support.py` 392 passed; 6 neighbour files 1183 passed (incl. cassette `--verify`); `make analyze` clean (336 files); full `make test` 3840 passed, 2 skipped, 0 failed (221.9 s); ReDoS probes with 100k-char inputs run in milliseconds (linear)
  - [x] Iteration 1: `TemuRule` in `wishenka/items/marketplaces.py` (constants `_TEMU_*`, hosts `temu.com`/`www.temu.com`, `matches`, `matches_host`, `product_identity`, `clean_url` with `sku_id`/`skuId` allowlist, `goods.html?goods_id=` and slug forms with optional locale, one `marketplace_url_cleaned` log with key names only), registered last in `_BUILTIN_RULES`, exported in `__all__`. No changes to parser/service/models/schemas/KNOWN_STORES/CHALLENGE_SIGNATURES (not required by the tests); AmazonEsRule/AliExpressRule untouched.
  - [x] Verification: `make test PYTEST_ARGS="tests/test_temu_support.py"` -> 246 passed (was 182 failed, 64 passed)
  - [x] Neighbours (aliexpress, amazon_es, marketplace_cassettes, international_currency_parsing, preview_supported_routes) -> 791 passed
  - [x] `make analyze` clean (ruff, format, mypy: 336 files)
  - [x] Full `make test` -> 3694 passed, 2 skipped, 0 failed (175 s); no pre-existing failures
  - [x] Review fix: `TemuRule` regexes now ASCII-only (`[0-9]`), `fullmatch` for goods_id/sku_id, `\Z` for path regexes; `%0A`/Arabic-Indic/fullwidth ids are not product links, such sku values are dropped; 13 new regression tests (section 27 of `tests/test_temu_support.py`)
  - [x] Re-verification: temu 259 passed; neighbours (6 files) 1050 passed; `make analyze` clean (336 files); full `make test` 3707 passed, 2 skipped, 0 failed (203 s)
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-412/40-code-cleanup.md`
  - [x] Comments on `_TEMU_*` regex choices and expanded `TemuRule`/`_identify`/`clean_url` docstrings (no behavior change); no dead code, unused names or import issues
  - [x] `make analyze` clean (ruff, format, mypy: 336 files)
  - [x] Targeted tests (6 files) -> 1050 passed
  - [x] Full `make test` -> 3707 passed, 2 skipped, 0 failed (245.7 s)
  - [ ] Acceptance gate
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-412/50-observability.md`
  - [x] Verified generic events for Temu with file:line (marketplace_url_cleaned names only, non-product link, redirect rejected, strict_price_dropped / strict_list_price_ignored); no Temu-specific gap, no production code changed
  - [x] Metrics: not applicable (grep in wishenka/items empty)
  - [x] Section 28 of `tests/test_temu_support.py`: 14 caplog tests (offline, scoped `_record_text`, secret-looking values)
  - [x] `make analyze` clean (ruff, format, mypy: 336 files)
  - [x] Targeted tests (6 files) -> 1064 passed
  - [x] Full `make test` -> 3721 passed, 2 skipped, 0 failed (223 s)
  - [ ] Acceptance gate
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-412/60-tech-debt.md`
  - [x] Amendment (blocker fix TD-1): TD-1 rewritten (empty-slug dead-link risk RESOLVED by design change; remaining unverified: `sku_id` key, locale shape, `goods.html` form; known limitation: different slugs not collapsed; trade-off of discarded alternatives; manual live check before release still recommended); TD-3/TD-5/TD-11/TD-12/TD-13 adjusted
  - [ ] Re-review of the blocker fix
  - [x] DoD 1-5 checked independently (no BLOCKER; documentation DoD pending Step 8)
  - [x] Debt recorded (unverified canonical form, anti-bot, locale shapes, rule boilerplate, committed-rule validation defects) with Jira mapping
  - [ ] Jira tickets for NEW items (orchestrator)
  - [ ] Acceptance gate
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md` (only file changed; no production code or tests touched)
  - [x] Overview: Temu entry in Key Capabilities (supported international stores)
  - [x] Section 2: `TemuRule` block (two hosts and raw-host check, accepted inputs, canonical forms as implemented, `sku_id`, safe-slug rule, generic fallback, log event, idempotence), hooks sentence, `_BUILTIN_RULES` now three rules, raw-host check note
  - [x] Section 5: `derive_store_name` (Temu override) and new subsection "Temu strict pricing"
  - [x] Section 6: product-link guard and "Product-link checks" now cover Temu (Temu specifics), anti-bot list states that NO Temu signatures were added and the consequence
  - [x] Section 11 / CLI: cassette catalog 16 cassettes (10 sanitized + 6 synthetic, 8 stores) with `temu_product` / `temu_antibot` entries, CLI comment updated
  - [x] Logging table: `marketplace_url_cleaned` (Temu `url_domain="temu"`), `strict_price_dropped`, `item_preview_non_product_link`, `item_preview_redirect_rejected` wording
  - [x] Troubleshooting: new 3c (Temu non-product / redirect), Temu bullets in 4 (anti-bot) and 6 (pricing), new 5d "Known limitations of Temu support" (WISHENKA-444, 445, 448, 450-453, 455-459, 461-465)
  - [x] Checks: no docs Makefile target exists; Markdown table column counts and cassette file count (16) verified manually
  - [ ] Review and acceptance gate
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-412/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-412/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-412/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-412/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-412/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
