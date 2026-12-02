# WISHENKA-465: Shared Marketplace Rule Helpers for Amazon.es, AliExpress, and Temu

## Goals

### Business Motivation

Each built-in marketplace normalization rule added to Wishenka (Amazon.es in WISHENKA-410, AliExpress in WISHENKA-411, Temu in WISHENKA-412) has copied the same boilerplate for exact domain matching, raw-host matching, query variant filtering, URL cleaning observability, and repeated URL/query parsing. As observed during WISHENKA-411 and WISHENKA-412, duplicating this logic across rules creates a direct maintenance and quality risk: defects or validation fixes have to be applied and verified separately in each copy, increasing the chance of drift or missed fixes, and inflating the cost of adding or maintaining marketplace rules.

The goal of this task is to consolidate those shared behaviors into reusable base-level capabilities so that:

- Common marketplace rule logic lives in one place instead of three (or four, where applicable to Miravia).
- Future marketplace rule fixes and additions are cheaper, safer, and consistent across stores.
- End-user behavior (URL recognition, canonicalization, product identity, store attribution, preview extraction) and operational observability (log events and fields) remain 100% unchanged.

## User Stories

- **As a product user**, when I paste a product or non-product link from Amazon.es, AliExpress, Temu, Miravia, or any other supported store, I receive the exact same cleaned link, store name, product recognition, and preview behavior as before, with zero regressions.
- **As a developer/maintainer**, I want exact domain matching, raw-host checking, variant parameter filtering, single-pass URL/query parsing, and URL-cleaning logging to be shared by the marketplace rules instead of duplicated in each rule, so that changes and bug fixes apply consistently without copy-paste maintenance.
- **As an operator**, I want the existing `marketplace_url_cleaned` log events, log levels, messages, and structured metadata fields (`event`, `url_domain`, `removed_params_count`, `removed_keys`) to remain identical for every store so that monitoring and log queries continue to work without adjustment.

## Definition of Done

1. **Duplication eliminated across target rules**: Exact domain matching, raw-host matching, variant parameter extraction/filtering, `marketplace_url_cleaned` logging, and redundant URL/query parsing in the Amazon.es, AliExpress, and Temu rules are replaced by shared base-rule capabilities.
2. **Identical functional behavior**: Every supported and unsupported URL for Amazon.es, AliExpress, Temu, Miravia, and all other built-in/configured stores produces the exact same domain match, raw-host acceptance, product identity, cleaned/canonical URL, and store name as before.
3. **Identical observability**: The `marketplace_url_cleaned` structured log event (level, message text, `url_domain`, `removed_params_count`, `removed_keys`, and condition for emitting the log) is unchanged for every rule.
4. **Existing test suites pass without modification**: All existing test suites for WISHENKA-410 (Amazon.es), WISHENKA-411 (AliExpress), WISHENKA-412 (Temu), and WISHENKA-413 (Miravia), as well as the full project test suite and static analysis, pass without modifying existing test assertions.
5. **No unintended scope expansion**: Existing input-validation defects documented separately (such as WISHENKA-462) and Miravia-specific URL policies are not altered as part of this refactoring.

## Task Description

### Programming Language

- **Python** (existing `wishenka.items` marketplace normalization subsystem).

### Problem Statement

In `wishenka/items/marketplaces.py`, the built-in rules for Amazon.es (`AmazonEsRule`), AliExpress (`AliExpressRule`), and Temu (`TemuRule`) duplicate several core behaviors:

1. **Exact domain matching**: Checking a normalized domain (lowercased, stripped, `www.` removed) against the rule's allowed domains without matching arbitrary subdomains.
2. **Raw-host matching**: Checking the raw host (lowercased, stripped, with `www.` preserved) against an allowed host set.
3. **Variant parameter filtering and tracking-key accounting**: Iterating over parsed query parameters to retain allowed variant parameter(s) and collect removed parameter keys.
4. **Cleaning observability**: Emitting the `marketplace_url_cleaned` info log with `url_domain`, `removed_params_count`, and `removed_keys` when parameters are removed.
5. **Redundant URL/query parsing**: Parsing the URL and its query string multiple times during a single clean operation (once during product identification and again during URL cleaning).

### Functional Requirements

1. **Shared exact domain matching**: Provide a reusable base capability for rules that match only their listed domains (after normalizing case, whitespace, and leading `www.`) rather than arbitrary subdomains.
2. **Shared raw-host matching**: Provide a reusable base capability for rules that restrict acceptance to an explicit set of raw hosts.
3. **Shared variant parameter filtering**: Provide a reusable base capability for extracting allowed variant parameters from query parameters while tracking all removed parameter keys, preserving each rule's existing parameter selection, ordering, validation, and deduplication rules (e.g., Amazon.es's `th`/`psc` first-value semantics; AliExpress's and Temu's first-valid `sku_id`/`skuId` semantics).
4. **Shared cleaning log emission**: Provide a reusable base capability for emitting the `marketplace_url_cleaned` structured log event whenever one or more parameters are removed, preserving each rule's exact message text and `url_domain` identifier.
5. **Single-pass URL/query parsing**: Avoid parsing the URL and query string twice within a rule's identification-and-cleaning flow when the identification step has already parsed them.

### Non-Functional Requirements

- **Behavioral equivalence**: This is a pure refactoring task; no external behavior, URL normalization output, error handling, or log output may change.
- **Test compatibility**: Existing tests for Amazon.es (410), AliExpress (411), Temu (412), and Miravia (413) must remain green without edits to those tests.
- **Performance**: Eliminating redundant URL/query parsing should maintain or improve per-URL cleaning efficiency.

### Scope and Boundaries

- **In Scope**:
  - Consolidating duplicated matching, host-checking, variant-parameter filtering, cleaning log emission, and redundant URL/query parsing across `AmazonEsRule`, `AliExpressRule`, and `TemuRule` via shared capabilities on `BaseMarketplaceRule`.
  - Assessing `MiraviaRule` (added in WISHENKA-413) for shared capabilities that are genuinely identical: `MiraviaRule` also duplicates exact domain matching, raw-host matching, and the `marketplace_url_cleaned` log block, and already reuses the shared slug-safety helper (`_temu_slug_is_safe`). Consolidating those identical parts (and keeping the shared slug-safety helper intact) is in scope provided Miravia's behavior, logs, and WISHENKA-413 tests remain completely unchanged.
- **Out of Scope**:
  - Changing URL normalization, validation, or canonicalization rules for any store (including known separate input-validation debt tracked in WISHENKA-462).
  - Altering `MiraviaRule`-specific policies that differ from Amazon.es/AliExpress/Temu (such as its custom URL-acceptance check, its denylist-based query parameter retention instead of variant allowlisting, or its fallback to returning the original URL on non-product links).
  - Changing `MarketplaceRegistry` call-count orchestration across service/parser layers (tracked separately in WISHENKA-451).
  - Moving hard-coded store allowlists or patterns to external configuration (tracked separately in WISHENKA-452).

### Main Domain Entities

- **Marketplace Rule (`BaseMarketplaceRule` and store rules)**: Domain-specific rule objects (Amazon.es, AliExpress, Temu, Miravia) responsible for domain/host matching, product identification, URL cleaning, and store metadata.
- **Product Link & Query Parameters**: User-supplied marketplace URLs containing path identifiers and query parameters split into retained variant/product parameters and removed tracking/noise parameters.
- **Cleaning Audit Event (`marketplace_url_cleaned`)**: Structured log record capturing the store domain label and the count and key names of stripped query parameters.

### Constraints and Assumptions

- **Constraint**: Existing test suites for WISHENKA-410, WISHENKA-411, WISHENKA-412, and WISHENKA-413 must pass without modification.
- **Constraint**: No changes to `parser.py`, `service.py`, or external configuration schemas are required or expected.
- **Assumption**: All behavioral contracts for Amazon.es, AliExpress, Temu, and Miravia are accurately pinned by the existing test suites and `ai-tasks/WISHENKA-412/60-tech-debt.md` (TD-8).

## Q&A

- **Q**: Should `MiraviaRule` and `_temu_slug_is_safe` be included or excluded?
  - **A**: `MiraviaRule` shares exact domain matching, raw-host matching, and the `marketplace_url_cleaned` log block, and already reuses `_temu_slug_is_safe`. Those identical shared parts are eligible for consolidation if behavior and WISHENKA-413 tests remain untouched; `MiraviaRule`'s distinct URL-acceptance, denylist query-filtering, and non-product fallback policies remain out of scope.
- **Q**: Should this task fix the input-validation issues noted in WISHENKA-412 TD-10?
  - **A**: No. Those are tracked separately in WISHENKA-462; this task must preserve exact current behavior of all rules.
