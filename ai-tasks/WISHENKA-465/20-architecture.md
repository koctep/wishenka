# WISHENKA-465: Shared Marketplace Rule Helpers for Amazon.es, AliExpress, and Temu

## Research

Inspected [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), its callers in [service.py](file:///home/src/wishenka/items/service.py), [parser.py](file:///home/src/wishenka/items/parser.py), and [schemas.py](file:///home/src/wishenka/items/schemas.py), the existing technical debt record [60-tech-debt.md](file:///home/src/ai-tasks/WISHENKA-412/60-tech-debt.md) (TD-8, TD-10), and the existing test suites:

- [test_amazon_es_support.py](file:///home/src/tests/test_amazon_es_support.py) (WISHENKA-410)
- [test_aliexpress_support.py](file:///home/src/tests/test_aliexpress_support.py) (WISHENKA-411)
- [test_temu_support.py](file:///home/src/tests/test_temu_support.py) (WISHENKA-412)
- [test_miravia_support.py](file:///home/src/tests/test_miravia_support.py) (WISHENKA-413)

### Duplication & Double-Parsing Findings in `wishenka/items/marketplaces.py`

1. **Exact domain matching (`matches`)**: `AmazonEsRule`, `AliExpressRule`, `TemuRule`, and `MiraviaRule` each override `BaseMarketplaceRule.matches(self, domain: str) -> bool` with near-identical normalization (`lower().strip()`, stripping one leading `"www."`, and checking membership in `self.domains` without wildcard subdomain fallback).
2. **Raw-host matching (`matches_host`)**: `AliExpressRule`, `TemuRule`, and `MiraviaRule` each override `BaseMarketplaceRule.matches_host(self, host: str) -> bool` with `host.lower().strip() in <RULE_HOSTS>`. `AmazonEsRule` currently relies on `matches` in `get_rule()` and checks `_AMAZON_ES_HOSTS` inside `clean_url()`.
3. **URL authority & port validation**: `AmazonEsRule.clean_url`, `AliExpressRule.product_identity`, and `TemuRule._identify` duplicate the same `try ... except ValueError` block (`urlsplit`/`urlparse`, `hostname.lower()`, `parts.port`, `host not in <HOSTS> or parts.username or parts.password`). Note: `TemuRule` intentionally uses `urlparse` (not `urlsplit`) so `;params` are stripped from `parts.path`.
4. **Variant parameter filtering**:
   - `AmazonEsRule.clean_url` retains the first value for each key in `_AMAZON_VARIANT_KEYS = ("th", "psc")` (ordered by `_AMAZON_VARIANT_KEYS`, no value regex, duplicate variant keys are *not* added to `removed`).
   - `AliExpressRule.clean_url` retains the first valid `sku_id`/`skuid` matching `_ALIEXPRESS_VARIANT_VALUE_RE.match(val)`, canonicalized to `sku_id`; all other parameters (including duplicate or invalid `sku_id`/`skuid`) are added to `removed`.
   - `TemuRule.clean_url` uses the same first-valid `sku_id`/`skuid` logic with `_TEMU_VARIANT_VALUE_RE.fullmatch(val)`, plus single-use consumption of `goods_id=<pid>` for `goods.html` links (any extra or mismatched `goods_id` is added to `removed`).
5. **`marketplace_url_cleaned` logging**: `AmazonEsRule`, `AliExpressRule`, `TemuRule`, and `MiraviaRule` all duplicate the identical `if removed: logger.info("Cleaned %d parameter(s) from <Label> URL", len(removed), extra={"event": "marketplace_url_cleaned", ...})` block, differing only in `url_domain` (`"amazon.es"`, `"aliexpress"`, `"temu"`, `"miravia"`) and the display label (`"Amazon.es"` vs `self.store_name`).
6. **Redundant URL/query parsing**:
   - `AliExpressRule.clean_url` calls `self.product_identity(url)` (`urlsplit`) and then calls `parse_qsl(urlsplit(url.strip()).query, ...)` a second time.
   - `TemuRule.clean_url` calls `self._identify(url)` (`urlparse` + `parse_qsl`) and then calls `parse_qsl(urlparse(url.strip()).query, ...)` a second time.
   - `MiraviaRule.clean_url` calls `self._identify(url)` (`urlsplit`) and then calls `urlsplit(url)` a second time.
7. **Out-of-scope items confirmed**:
   - `_temu_slug_is_safe` is already shared between `TemuRule` and `MiraviaRule` and remains intact.
   - `MiraviaRule.accepts_url`, denylist-based query filtering, and non-product fallback (`return url`) are Miravia-specific policies and remain untouched.
   - Input-validation defects from WISHENKA-412 TD-10 (tracked in WISHENKA-462) are out of scope; current validation semantics (`match` vs `fullmatch`, no regex on Amazon `th`/`psc`) must be preserved.

## Implementation Plan

1. **Extend `BaseMarketplaceRule` in `wishenka/items/marketplaces.py`** with declarative flags and shared protected helper methods:
   - `exact_domain_match: bool = False` — when `True`, `BaseMarketplaceRule.matches()` skips the `endswith("." + d)` subdomain fallback.
   - `allowed_hosts: frozenset[str] | None = None` — when set, `BaseMarketplaceRule.matches_host()` checks `host.lower().strip() in self.allowed_hosts`.
   - `_parse_allowed_url(self, url: str, *, parse_fn: Callable[[str], SplitResult | ParseResult] = urlsplit)` — parses `(url or "").strip()`, checks `parts.port`, rejects userinfo (`username`/`password`), and verifies `host in self.allowed_hosts`.
   - `_filter_variant_params(...)` — shared query-parameter filter supporting both multi-key allowlist (`AmazonEsRule`) and canonical first-valid-value (`AliExpressRule`, `TemuRule`, with optional `skip_once` for Temu's `goods_id`).
   - `_log_url_cleaned(self, removed: Sequence[str], *, url_domain: str, label: str | None = None)` — emits the exact `marketplace_url_cleaned` info log when `removed` is non-empty.
2. **Refactor `AmazonEsRule`, `AliExpressRule`, `TemuRule`, and `MiraviaRule`**:
   - Set `exact_domain_match = True` and `allowed_hosts = <RULE_HOSTS>` on each rule; remove the redundant `matches` and `matches_host` overrides.
   - Introduce/update `_identify(url)` on `AliExpressRule`, `TemuRule`, and `MiraviaRule` to return parsed URL components/query tuples so `clean_url()` performs single-pass parsing.
   - Replace duplicated variant loops and `logger.info` blocks with `_filter_variant_params` and `_log_url_cleaned`.
3. **Verify**: Run existing tests for 410/411/412/413, the new repro test, `make test`, and `make analyze`.

**Mandatory — Failing Repro (next Step 3):**
- **File**: `tests/test_wishenka_465_shared_helpers_repro.py` (with module-level `pytestmark = pytest.mark.timeout(15)`).
- **What it asserts**:
  1. Single-pass URL/query parsing: monkeypatches `wishenka.items.marketplaces.urlsplit`, `urlparse`, and `parse_qsl` with counting wrappers and asserts that `AliExpressRule().clean_url(...)`, `TemuRule().clean_url(...)`, and `MiraviaRule().clean_url(...)` each parse the URL and query string at most once per call.
  2. Shared base-rule contract: asserts that `AmazonEsRule`, `AliExpressRule`, `TemuRule`, and `MiraviaRule` inherit `matches` (and `matches_host`) from `BaseMarketplaceRule` rather than overriding them, and that `BaseMarketplaceRule` exposes `exact_domain_match`, `allowed_hosts`, `_filter_variant_params`, and `_log_url_cleaned`.
  3. Behavioral & observability parity: asserts exact canonical URLs and `marketplace_url_cleaned` `caplog` fields (`url_domain`, `removed_params_count`, `removed_keys`) across all four rules.
- **How failure is forced**: No external network or DB dependencies; runs purely in-memory against `wishenka.items.marketplaces`. Fails before Step 4 because `AliExpressRule`, `TemuRule`, and `MiraviaRule` parse URLs/queries twice in `clean_url`, override `matches`/`matches_host`, and `BaseMarketplaceRule` lacks the shared attributes/helpers.
- **Sequencing**: Step 2 (this design) → Step 3 (write red test & confirm failure) → Step 4 (implement shared helpers & refactor rules until red test and all 410/411/412/413 suites are green).

## Architecture

### Module & Inheritance Diagram

```mermaid
classDiagram
    class BaseMarketplaceRule {
        +tuple~str~ domains
        +str store_name
        +bool exact_domain_match = False
        +frozenset~str~|None allowed_hosts = None
        +matches(domain) bool
        +matches_host(host) bool
        #_parse_allowed_url(url, parse_fn)
        #_filter_variant_params(query, ...)
        #_log_url_cleaned(removed, url_domain, label)
    }

    class AmazonEsRule {
        +exact_domain_match = True
        +allowed_hosts = _AMAZON_ES_HOSTS
        +clean_url(url) str
    }

    class AliExpressRule {
        +exact_domain_match = True
        +allowed_hosts = _ALIEXPRESS_HOSTS
        #_identify(url)
        +product_identity(url) str|None
        +clean_url(url) str
    }

    class TemuRule {
        +exact_domain_match = True
        +allowed_hosts = _TEMU_HOSTS
        #_identify(url)
        +product_identity(url) str|None
        +clean_url(url) str
    }

    class MiraviaRule {
        +exact_domain_match = True
        +allowed_hosts = _MIRAVIA_HOSTS
        +accepts_url(url) bool
        #_identify(url)
        +product_identity(url) str|None
        +clean_url(url) str
    }

    BaseMarketplaceRule <|-- AmazonEsRule
    BaseMarketplaceRule <|-- AliExpressRule
    BaseMarketplaceRule <|-- TemuRule
    BaseMarketplaceRule <|-- MiraviaRule
```

### Component Responsibilities & Interfaces

1. **`BaseMarketplaceRule` (`wishenka/items/marketplaces.py`)**
   - **Pattern**: Template Method / Declarative Configuration via class attributes (`exact_domain_match`, `allowed_hosts`) and protected helper methods.
   - **Justification**: `MarketplaceRegistry.get_rule()` and `service.py` already interact with rules via `BaseMarketplaceRule` / `MarketplaceRule` protocol. Adding declarative attributes and protected helpers on `BaseMarketplaceRule` requires zero changes to `MarketplaceRegistry`, `parser.py`, `service.py`, or `schemas.py`.
   - **Interface**:
     - `matches(self, domain: str) -> bool`: Normalizes `domain` (`lower().strip()`, strips one leading `"www."`). Returns `True` if in `self.domains`; if `self.exact_domain_match` is `True`, returns `False`; otherwise checks `endswith("." + d)`.
     - `matches_host(self, host: str) -> bool`: Returns `True` if `self.allowed_hosts is None`, else `host.lower().strip() in self.allowed_hosts`.
     - `_parse_allowed_url(self, url: str, *, parse_fn: Callable[[str], SplitResult | ParseResult] = urlsplit) -> SplitResult | ParseResult | None`: Parses stripped URL, validates `parts.port` (catching `ValueError`), rejects `parts.username` / `parts.password`, and checks `host in self.allowed_hosts`.
     - `_filter_variant_params(self, query: Sequence[tuple[str, str]], *, variant_keys: tuple[str, ...], canonical_key: str | None = None, value_validator: Callable[[str], object] | None = None, dedup_as_removed: bool = True, skip_once: tuple[str, str] | None = None) -> tuple[list[tuple[str, str]], list[str]]`:
       - When `canonical_key` is `None` (Amazon.es): records first value per lowercased key in `variant_keys`; returns `[(k, selected[k]) for k in variant_keys if k in selected]` and `removed` (excluding duplicate variant keys when `dedup_as_removed=False`).
       - When `canonical_key` is set (AliExpress, Temu): records first value matching `value_validator(val)` under `canonical_key`; all other parameters (including duplicates/invalid values) are appended to `removed`, except at most one `(key.lower(), val) == skip_once` match.
     - `_log_url_cleaned(self, removed: Sequence[str], *, url_domain: str, label: str | None = None) -> None`: Logs `"Cleaned %d parameter(s) from %s URL"` at `INFO` with `extra={"event": "marketplace_url_cleaned", "url_domain": url_domain, "removed_params_count": len(removed), "removed_keys": list(removed)}` if `removed` is non-empty.

2. **Concrete Store Rules (`AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`)**
   - **`AmazonEsRule`**: Uses `exact_domain_match = True`, `allowed_hosts = _AMAZON_ES_HOSTS`, `_parse_allowed_url`, `_filter_variant_params(..., dedup_as_removed=False)`, and `_log_url_cleaned(..., url_domain="amazon.es", label="Amazon.es")`.
   - **`AliExpressRule`**: Uses `exact_domain_match = True`, `allowed_hosts = _ALIEXPRESS_HOSTS`, `_identify(url) -> tuple[str, str] | None` (returning `(pid, parts.query)`), `_filter_variant_params(..., canonical_key="sku_id", value_validator=_ALIEXPRESS_VARIANT_VALUE_RE.match)`, and `_log_url_cleaned(..., url_domain="aliexpress")`.
   - **`TemuRule`**: Uses `exact_domain_match = True`, `allowed_hosts = _TEMU_HOSTS`, `_identify(url) -> tuple[str, str | None, list[tuple[str, str]]] | None` (returning `(pid, slug, query)` using `parse_fn=urlparse`), `_filter_variant_params(..., canonical_key="sku_id", value_validator=_TEMU_VARIANT_VALUE_RE.fullmatch, skip_once=("goods_id", pid) if slug is None else None)`, and `_log_url_cleaned(..., url_domain="temu")`.
   - **`MiraviaRule`**: Uses `exact_domain_match = True`, `allowed_hosts = _MIRAVIA_HOSTS`, `_identify(url)` returning `(identity, parts, kept, removed)` so `clean_url()` reuses `parts` without a second `urlsplit`, and `_log_url_cleaned(..., url_domain="miravia")`. Keeps `accepts_url`, `_temu_slug_is_safe`, denylist query filtering, and non-product `return url` fallback unchanged.

### Module Interaction (Single-Pass `clean_url` Flow)

1. `MarketplaceRegistry.clean_url(url)` → `get_rule(url)` (uses inherited `matches` and `matches_host`) → `rule.clean_url(url)`.
2. Inside `rule.clean_url(url)`:
   - Calls `self._identify(url)` (or `self._parse_allowed_url(url)` for Amazon.es) **once**.
   - If non-product / invalid authority → delegates to `super().clean_url(url)` (or `return url` for Miravia).
   - Filters query parameters via `self._filter_variant_params(...)` (or Miravia's denylist).
   - Assembles canonical URL with `urlunsplit(...)`.
   - Emits observability log via `self._log_url_cleaned(...)`.

## Q&A

- **Q**: Why keep `TemuRule` on `urlparse` while `AmazonEsRule` and `AliExpressRule` use `urlsplit`?
  - **A**: `urlparse` separates `;params` from `parts.path` into `parts.params`, which `TemuRule` relies on to strip `;params` from Temu product paths (documented in WISHENKA-412 TD-1). Parameterizing `parse_fn=urlparse` in `_parse_allowed_url` preserves exact behavior.
- **Q**: Why parameterize `dedup_as_removed` in `_filter_variant_params`?
  - **A**: `AmazonEsRule` currently does not log duplicate `th`/`psc` keys as removed, whereas `AliExpressRule` and `TemuRule` log duplicate `sku_id`/`skuid` keys as removed. Preserving this distinction guarantees 100% log parity with existing tests.
