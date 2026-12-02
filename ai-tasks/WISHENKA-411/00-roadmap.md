# Roadmap: WISHENKA-411

## Task Metadata

- **Implementation language**: Python (existing `wishenka.items` subsystem)

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-411/00-roadmap.md`
  - `ai-tasks/WISHENKA-411/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-411/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - [x] Test: `tests/test_aliexpress_support.py` (221 parametrized cases, module-level `pytest.mark.timeout(15)`, offline)
  - [x] Fixtures: `tests/cassettes/marketplaces/aliexpress_product.yaml` (200, JSON-LD USD 23.99, uri = CANON_SKU) and `aliexpress_antibot.yaml` (403, uri = CANON); synthetic, `test_marketplace_cassettes.py` stays green
  - [x] Run: `make test PYTEST_ARGS="tests/test_aliexpress_support.py"` (make exit 2: 162 failed, 59 passed; 59 = pinned guards for out-of-scope hosts, other stores, SSRF, defaults)
  - [x] Observed failure: assertion-level reasons only (no import/fixture errors): no rule/canonical form (`get_rule is None`, clean_url keeps noise), ambiguous currency/price not emptied (`12.34 is None`, `'RUB' is None`), page store name wins, no `not_a_product_link`/`redirected_off_product`, signatures missing from `CHALLENGE_SIGNATURES`, `CassetteMissError` on non-canonical request URL (8 cases)
  - [x] Neighbours green: test_amazon_es_support, test_marketplace_cassettes, test_international_currency_parsing, test_preview_supported_routes (559 passed); `make analyze` clean
  - [x] Deviations: dedicated per-host DNS stub delegating literal IPs to the real SSRF check; positive redirect control uses a dirty input URL so it is red before canonicalization; item 8 pins "generic cleaning" as unchanged input (measured)
- [x] **STEP 4: Development**
  - [x] Iteration 1 (slice 1): `BaseMarketplaceRule` hooks (`strict_pricing`, `requires_product_url`, `matches_host`, `product_identity`), raw-host check in `get_rule`, always-on `AliExpressRule` (five hosts, canonical `www.aliexpress.com/item/<id>.html[?sku_id]`)
  - [x] Iteration 2 (slice 2): parser strict pricing (`_lookup_rule`, `explicit_currency`, `extract_currency(allow_ambiguous_symbols)`, `_offers_price_is_ambiguous`, list-price pruning); `currency: str | None` in `ExtractedMetadata`/`ItemPreviewDTO`
  - [x] Iteration 3 (slices 3-4): service non-product link (`not_a_product_link`), redirect identity check (`redirected_off_product`), AliExpress anti-bot signatures
  - [x] Verification: `tests/test_aliexpress_support.py` 221 passed; neighbours 559 passed; `make analyze` clean
- [x] **STEP 5: Code Cleanup**
  - [x] `make analyze` (ruff, format, mypy) clean
  - [x] Removed two `type: ignore[attr-defined]` in service.py via `isinstance(rule, BaseMarketplaceRule)` narrowing
  - [x] Docstrings for `extract_currency` / `explicit_currency` (strict-mode `US $`); comment on `_lookup_rule`
  - [x] Targeted tests: 780 passed
  - [x] Full `make test`: 3437 passed, 2 skipped
  - [ ] Acceptance gate
  - `ai-tasks/WISHENKA-411/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - [x] Verified existing events: `marketplace_url_cleaned`, `item_preview_non_product_link`, `item_preview_redirect_rejected`, anti-bot events fire for the three new signatures
  - [x] Added DEBUG `strict_price_dropped` (`ambiguous_price`, `ambiguous_currency`) and `strict_list_price_ignored` in parser.py (domain + reason only)
  - [x] Metrics: not applicable (no metrics infrastructure in `wishenka/items`)
  - [x] Tests: section 25 of `tests/test_aliexpress_support.py` (caplog, record-scoped)
  - [x] `make analyze` clean; targeted 791 passed; full `make test`: 3448 passed, 2 skipped
  - [ ] Acceptance gate
  - `ai-tasks/WISHENKA-411/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - [x] Analysis of the diff, tests and cassettes against requirements and architecture; DoD 1-5 checked independently (no BLOCKER)
  - [x] Debt recorded: 16 items (7 existing WISHENKA-444..453 mappings, 8 NEW, 1 Step 8 follow-through)
  - [x] Step 8 follow-through: `doc/dev/items.md` AliExpress section (TD-14, required in Step 8, not a Jira ticket)
  - [ ] Acceptance gate
  - `ai-tasks/WISHENKA-411/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/items.md` updated (only doc file changed)
    - Key Capabilities: AliExpress store entry (hosts, canonical form, strict pricing)
    - Section 2: `BaseMarketplaceRule` hooks (`strict_pricing`, `requires_product_url`, `matches_host`, `product_identity`); `AliExpressRule` (five hosts, canonical form, `sku_id`, generic fallback); `_BUILTIN_RULES`; raw-host check in `MarketplaceRegistry.get_rule`
    - Section 5: `derive_store_name` override; new subsection "AliExpress strict pricing" (`_lookup_rule`, `explicit_currency`, `extract_currency(allow_ambiguous_symbols)`, list prices, `currency: str | None` deviation)
    - Section 6: product-link guard, "AliExpress product-link checks" (`not_a_product_link`, `redirected_off_product`, cache path), three new anti-bot signatures, fallback reasons
    - Section 11: cassette catalog now 14 cassettes / 7 stores (counted in `tests/cassettes/marketplaces`), AliExpress entries, CLI comment
    - Domain Models: `currency: str | None`
    - Logging: `strict_price_dropped`, `strict_list_price_ignored`, `item_preview_non_product_link`, `item_preview_redirect_rejected`
    - Troubleshooting: anti-bot AliExpress note, new 3b, pricing note, new 5c "Known limitations of AliExpress support" (WISHENKA-454..461, 444, 445, 448, 450..453)
    - Checks: no docs Makefile target exists; manual lint (no tabs/trailing spaces, table columns consistent); `tests/test_marketplace_cassettes.py` 29 passed
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-411/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-411/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-411/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-411/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-411/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
