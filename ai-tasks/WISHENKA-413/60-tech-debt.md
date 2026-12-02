# WISHENKA-413: Technical Debt Analysis

Scope: `git diff HEAD` across `wishenka/items/{marketplaces,parser,schemas,service}.py`, `wishenka/wishlists/{alembic/env.py,alembic/versions/allow_missing_currency.py,db_models.py,models.py,repo_ops.py,repository.py,schemas.py,service.py,store.py}`, `wishenka/web/{routes/items.py,routes/items_ui.py,templates/partials/item_edit_modal.html,templates/partials/item_preview_card.html}`, `wishenka/bot/capture.py`, `tests/test_miravia_support.py`, `tests/test_miravia_currency_repro.py`, `tests/cassettes/marketplaces/miravia_{product,antibot}.yaml`, and `doc/dev/migrations.md`, evaluated against `10-requirements.md`, `20-architecture.md` (including accepted risks 1–12), `40-code-cleanup.md`, and `50-observability.md`.

Classification: **BLOCKER** = broken, incomplete, or unsafe relative to DoD or missing pytest timeouts; **NON-BLOCKER** = accepted trade-off or deferred improvement. New follow-up items leave Jira links unset for Phase D creation; items mapping to existing debt reference the existing key without creating duplicates.

## Blocker Review

No Step 7 **BLOCKER** found:
- **DoD 1–4**: Met. `MiraviaRule` matches only `miravia.es` / `www.miravia.es` without ports/credentials (`accepts_url`), strips only `utm_*`/`gclid`/`fbclid`, preserves unknown query parameters/locale/scheme/host/fragment, enforces `require_bound_offer` / `strict_number_format` / `strict_offer_currencies` / `strict_pricing`, and propagates nullable `currency` end-to-end (including the guarded `allow_missing_currency` SQLite migration) without changing non-Miravia store defaults.
- **Test Timeouts (`do-testing`)**: Verified `pytestmark = pytest.mark.timeout(...)` is present in `tests/test_miravia_support.py` (`15`), `tests/test_miravia_currency_repro.py` (`30`), `tests/test_history_access_control.py` (`30`), and `tests/test_temu_support.py` (`15`).
- **DoD 5 (Docs)**: `doc/dev/items.md` does not yet document Miravia support, denylist rules, `strict_number_format` / `strict_offer_currencies` / `require_bound_offer`, or the updated cassette count (`16 -> 18`). This is the planned work of **Step 8** (`td-70-dev-docs`) and must be completed before closing WISHENKA-413.

## Shortcuts Taken

### TD-1 Unverified Miravia URL structure, `-s<sku>` variant semantics, and live HTML/JSON-LD markup (Priority: High) — NON-BLOCKER (NEW)
- **Context**: Accepted risks 1 and 12 in `20-architecture.md`. Only one indexed product URL was observed; `tests/cassettes/marketplaces/miravia_product.yaml` and `miravia_antibot.yaml` are synthetic hand-written fixtures, not live captures.
- **Impact**: If Miravia uses different product URL shapes, encodes variants in query parameters without matching `Offer.url`, or serves JS-rendered/non-JSON-LD pricing, `MiraviaRule` degrades safely to manual entry (`not_a_product_link` or empty `price`/`currency`), but auto-fill coverage on live Miravia links is unverified.
- **Remediation**: Perform a manual live verification against `miravia.es` and `www.miravia.es` (similar to `WISHENKA-463` for Temu), capture real non-circumventing responses into cassettes (`WISHENKA-445` pattern), and adjust URL/markup assumptions if needed.

### TD-2 Potential tracking parameters remain in cleaned URLs and affect redirect identity (Priority: Medium) — NON-BLOCKER (NEW)
- **Context**: Accepted risks 2 and 6 in `20-architecture.md` (Decision D-1, D-6). `MiraviaRule` uses a minimal denylist (`utm_*`, `gclid`, `fbclid`) and includes all retained raw query segments in `product_identity`.
- **Impact**: Unconfirmed parameters (`spm`, `scm`, `scm_id`, `scm-url`, `pvid`, `clicktrackinfo`, `pdp_npi`, `pdp_ext_f`, `algo_pvid`, `algo_exp_id`, `ref`, `src`, `from`) stay in saved links, and harmless query-parameter reordering on redirect triggers `redirected_off_product`.
- **Remediation**: Verify the role of these parameters on live Miravia links and move confirmed tracking keys into the Miravia denylist.

### TD-3 No Miravia-specific anti-bot signatures in `CHALLENGE_SIGNATURES` (Priority: Medium) — NON-BLOCKER (existing `WISHENKA-455` / `WISHENKA-456` / `WISHENKA-444` / `WISHENKA-445`)
- **Context**: Decision D-8, accepted risk 3. Miravia challenge tokens are unknown, so `CHALLENGE_SIGNATURES` was left unchanged.
- **Impact**: HTTP 200 OK protection pages without generic challenge tokens or off-product redirects are parsed as normal pages (junk title with empty price/currency due to strict/bound pricing).
- **Remediation**: Covered by existing real-response capture and challenge-handling debt (`WISHENKA-445`, `WISHENKA-455`, `WISHENKA-456`, `WISHENKA-444`).

### TD-4 Conservative price rejection on query/fragment URLs and 3-decimal-digit strings (Priority: Medium) — NON-BLOCKER (NEW)
- **Context**: Decisions D-9, D-12; accepted risks 7, 12. `_bound_offer_price` drops price and currency whenever the cleaned URL has any query string or fragment, when `Offer.url != url`, on `AggregateOffer` or OG/Microdata-only pages, and `_bound_price_value` drops string prices with a single `.` or `,` followed by 3 digits and a non-zero integer part (`"1.234"`, `"12,345 €"`).
- **Impact**: Valid variant URLs carrying query parameters (e.g. `?sku=5`) or fragments, and machine-formatted 3-decimal-place price strings, degrade to manual price/currency entry.
- **Remediation**: Once live Miravia variant URLs and structured data are verified (TD-1), relax `_bound_offer_price` for confirmed variant query keys if appropriate.

### TD-5 Non-canonicalized host/scheme/locale/slug variants and generic fallback for ports/credentials/deep paths (Priority: Low) — NON-BLOCKER (NEW)
- **Context**: Decisions D-2, D-4, D-7; accepted risks 4, 8, 10. `miravia.es` vs `www.miravia.es`, `http` vs `https`, locale prefixes (`/es/` vs `/es-es/`), and differing slugs for the same `-i<id>` are preserved verbatim. URLs with ports (`miravia.es:8443`), credentials, >2 leading path segments, or non-allowlisted query characters fall back to generic handling or `not_a_product_link`.
- **Impact**: Duplicate wish URLs for the same product are not collapsed, and non-standard URLs degrade to manual entry.

## Code Quality Issues

### TD-6 Cross-rule dependency on `_temu_slug_is_safe` (Priority: Low) — NON-BLOCKER (existing `WISHENKA-465`)
- **Location**: `wishenka/items/marketplaces.py` (`MiraviaRule._identify`).
- **Issue**: Accepted risk 9. `MiraviaRule._identify` calls `TemuRule`'s private `_temu_slug_is_safe` helper directly, creating coupling and a misleading name. Extracting a shared path-segment safety helper is already tracked in `WISHENKA-465`.

### TD-7 Hardcoded Miravia limits and coupling of `strict_number_format` / `strict_offer_currencies` to `require_bound_offer` (Priority: Low) — NON-BLOCKER (NEW)
- **Location**: `wishenka/items/marketplaces.py` (`_MIRAVIA_HOSTS`, `_MIRAVIA_ITEM`, `_MIRAVIA_QUERY`, URL/query length bounds `4096`/`2048`, path segment limit `1..3`) and `wishenka/items/parser.py` (`_bound_offer_price` JSON-LD `budget = 200`, `depth > 16`, `len(node) > 200`).
- **Issue**: `BaseMarketplaceRule` defines `strict_number_format` and `strict_offer_currencies` as separate flags, but `HtmlMetadataExtractor.extract` only invokes `_bound_offer_price` / `_bound_price_value` when `require_bound_offer=True`. Any future rule enabling `strict_number_format` or `strict_offer_currencies` without `require_bound_offer` would silently not enforce them.

### TD-8 Pre-existing shared marketplace debt (Priority: Low) — NON-BLOCKER (existing `WISHENKA-457` / `WISHENKA-458` / `WISHENKA-459` / `WISHENKA-462`)
- **Context**: Accepted risks 5 and 11 in `20-architecture.md`. Non-Miravia degraded DTOs still default to `RUB` (`WISHENKA-459`), off-list redirects download the response body before `product_identity` discards it (`WISHENKA-457`), strict pricing is opt-in (`WISHENKA-458`), and AliExpress/Amazon.es input validation remains separate (`WISHENKA-462`).

## Missing Tests

- **Live Miravia response verification**: Only synthetic cassettes (`miravia_product.yaml`, `miravia_antibot.yaml`) exist; real-site structure and redirect behavior are untested in CI (tracked in TD-1).
- **Independent flag coverage**: `strict_number_format=True` and `strict_offer_currencies=True` are tested through `MiraviaRule` (`require_bound_offer=True`), not independently with `require_bound_offer=False` (tracked in TD-7).

## Performance Concerns

- No new performance regressions: `MiraviaRule._identify` bounds input length (`<= 4096`) and query length (`<= 2048`) linearly, and `_bound_offer_price` bounds JSON-LD traversal to 200 nodes and depth 16 (`len(list) <= 200`).
- Pre-existing off-list redirect behavior downloads the target page before `product_identity` rejects it (`WISHENKA-457`).

## Follow-up Tasks

- [x] **Step 8 (in-task, required for DoD 5)**: Update `doc/dev/items.md` with Miravia support, denylist rules, `strict_number_format` / `strict_offer_currencies` / `require_bound_offer` hooks, known limitations, and cassette count (`16 -> 18`).
- [ ] **Verify live Miravia URLs, `-s<sku>` variant behavior, and capture real response fixtures** (Priority: High) — check `miravia.es` / `www.miravia.es` product links, variant selection, share links, and structured-data/anti-bot HTML; replace synthetic cassettes where possible (TD-1). Jira: [WISHENKA-466](https://pypost.atlassian.net/browse/WISHENKA-466)
- [ ] **Confirm Miravia tracking query parameters (`spm`, `scm`, `pvid`, `clicktrackinfo`, etc.) and expand denylist** (Priority: Medium) — verify which retained query keys are pure tracking vs variant selectors and update `MiraviaRule` denylist (TD-2). Jira: [WISHENKA-467](https://pypost.atlassian.net/browse/WISHENKA-467)
- [ ] **Support confirmed variant query parameters in `_bound_offer_price` if live Miravia uses query-based variants** (Priority: Medium) — avoid dropping valid variant prices when confirmed variant query keys are present (TD-4). Jira: [WISHENKA-468](https://pypost.atlassian.net/browse/WISHENKA-468)
- [ ] **Decouple `strict_number_format` and `strict_offer_currencies` from `require_bound_offer` in `HtmlMetadataExtractor`** (Priority: Low) — ensure each rule flag works independently in `parser.py` and add unit tests (TD-7). Jira: [WISHENKA-469](https://pypost.atlassian.net/browse/WISHENKA-469)
- [ ] **Evaluate Miravia URL canonicalization / unsafe-query alphabet expansion from real links** (Priority: Low) — review whether non-canonical forms or additional query characters should be normalized/accepted (TD-5). Jira: [WISHENKA-470](https://pypost.atlassian.net/browse/WISHENKA-470)
- `NON-BLOCKER — existing`: Reuse/update `WISHENKA-465` (shared slug-safety helper replacing `_temu_slug_is_safe`), `WISHENKA-445` / `WISHENKA-455` / `WISHENKA-456` / `WISHENKA-444` (real challenge captures & anti-bot/junk-title handling), `WISHENKA-457` (off-list redirect body download), `WISHENKA-458` (strict pricing across stores), `WISHENKA-459` (non-Miravia nullable currency defaults).
