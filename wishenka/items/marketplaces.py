"""Marketplace registry and normalization rules for major e-commerce platforms."""

import logging
import re
from pathlib import Path
from typing import Protocol, runtime_checkable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from wishenka.items.parser import extract_domain
from wishenka.items.rules_config import (
    DEFAULT_TRACKING_KEYS,
    DEFAULT_TRACKING_PREFIXES,
    DEFAULT_TRACKING_VALUE_RULES,
    MarketplaceRuleConfig,
    MarketplaceRulesManager,
    MarketplaceRulesSnapshot,
)

logger = logging.getLogger("wishenka.items")

TRACKING_QUERY_PREFIXES = DEFAULT_TRACKING_PREFIXES
TRACKING_QUERY_KEYS = set(DEFAULT_TRACKING_KEYS)


def _is_tracking_param(key_lower: str, val_lower: str, snapshot: MarketplaceRulesSnapshot) -> bool:
    """Return True if a query parameter matches any active tracking rule."""
    if any(key_lower.startswith(prefix) for prefix in snapshot.tracking_prefixes):
        return True
    if any(rule.matches(key_lower, val_lower) for rule in snapshot.tracking_value_rules):
        return True
    return key_lower in snapshot.tracking_keys


def clean_url(url: str) -> str:
    """Strip marketing tracking parameters (utm_*, clid, from=share*, etc.) from URL."""
    if not url:
        return ""
    stripped = url.strip()
    try:
        parts = urlsplit(stripped)
    except Exception:
        return stripped

    if not parts.scheme or not parts.netloc:
        return stripped

    query_tuples = parse_qsl(parts.query, keep_blank_values=True)
    if not query_tuples:
        return stripped

    snapshot = _default_manager.get_snapshot()
    cleaned_tuples: list[tuple[str, str]] = []
    removed_keys: list[str] = []
    for key, val in query_tuples:
        if _is_tracking_param(key.lower(), val.lower(), snapshot):
            removed_keys.append(key)
            continue
        cleaned_tuples.append((key, val))

    if removed_keys:
        new_query = urlencode(cleaned_tuples)
        result = urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))
        domain = extract_domain(stripped)
        logger.info(
            "Cleaned %d tracking parameter(s) from URL for domain %s",
            len(removed_keys),
            domain,
            extra={
                "event": "marketplace_url_cleaned",
                "url_domain": domain,
                "removed_params_count": len(removed_keys),
                "removed_keys": removed_keys,
            },
        )
        return result

    return stripped


@runtime_checkable
class MarketplaceRule(Protocol):
    """Protocol for marketplace-specific extraction and normalization rules."""

    domains: tuple[str, ...]
    store_name: str
    store_icon_url: str | None

    def matches(self, domain: str) -> bool:
        """Check if rule matches the target domain."""
        ...

    def clean_url(self, url: str) -> str:
        """Strip tracking parameters and normalize canonical product URL."""
        ...


class BaseMarketplaceRule:
    """Base implementation for marketplace rules."""

    domains: tuple[str, ...] = ()
    store_name: str = ""
    store_icon_url: str | None = None
    # When True the rule's store name beats page-provided names (og:site_name, brand).
    store_name_overrides_page: bool = False
    # When True ambiguous price/currency is dropped (both fields empty) instead of guessed.
    strict_pricing: bool = False
    # When True the service requires source and final links to identify the same product.
    requires_product_url: bool = False

    def matches_host(self, host: str) -> bool:
        """Check the raw host (with ``www.``) of the link; by default every host is accepted."""
        return True

    def product_identity(self, url: str) -> str | None:
        """Return a product identifier for the link, or None (default: unsupported)."""
        return None

    def matches(self, domain: str) -> bool:
        """Check if rule matches domain or domain alias."""
        if not domain:
            return False
        clean = domain.lower().strip()
        if clean.startswith("www."):
            clean = clean[4:]
        if clean in self.domains:
            return True
        return any(clean.endswith("." + d) for d in self.domains)

    def clean_url(self, url: str) -> str:
        """Strip tracking parameters using general clean_url utility."""
        return clean_url(url)


class ConfiguredMarketplaceRule(BaseMarketplaceRule):
    """Marketplace rule constructed from external configuration."""

    def __init__(
        self,
        *,
        store_name: str,
        domains: tuple[str, ...],
        store_icon_url: str | None = None,
    ) -> None:
        self.store_name = store_name
        self.domains = domains
        self.store_icon_url = store_icon_url

    @classmethod
    def from_config(cls, config: MarketplaceRuleConfig) -> "ConfiguredMarketplaceRule":
        """Build a ConfiguredMarketplaceRule from a validated config entry."""
        return cls(
            store_name=config.name,
            domains=config.domains,
            store_icon_url=config.icon_url,
        )


class OzonRule(BaseMarketplaceRule):
    """Ozon marketplace normalization rule."""

    domains: tuple[str, ...] = ("ozon.ru", "ozon.by", "ozon.kz")
    store_name: str = "Ozon"
    store_icon_url: str | None = None


class WildberriesRule(BaseMarketplaceRule):
    """Wildberries marketplace normalization rule."""

    domains: tuple[str, ...] = ("wildberries.ru", "wb.ru")
    store_name: str = "Wildberries"
    store_icon_url: str | None = None


class YandexMarketRule(BaseMarketplaceRule):
    """Yandex Market normalization rule."""

    domains: tuple[str, ...] = ("market.yandex.ru", "yandex.ru")
    store_name: str = "Яндекс Маркет"
    store_icon_url: str | None = None


class AvitoRule(BaseMarketplaceRule):
    """Avito marketplace normalization rule."""

    domains: tuple[str, ...] = ("avito.ru", "m.avito.ru", "avito.st")
    store_name: str = "Авито"
    store_icon_url: str | None = None


class MegamarketRule(BaseMarketplaceRule):
    """Megamarket normalization rule."""

    domains: tuple[str, ...] = ("megamarket.ru", "sbermegamarket.ru")
    store_name: str = "Мегамаркет"
    store_icon_url: str | None = None


_AMAZON_ES_HOSTS = frozenset({"amazon.es", "www.amazon.es"})
_AMAZON_PRODUCT_PATH_RE = re.compile(
    r"^/(?:[^/]+/)*?(?:dp|gp/product)/(?P<asin>[A-Za-z0-9]{10})(?=/|$)", re.IGNORECASE
)
_AMAZON_VARIANT_KEYS = ("th", "psc")


class AmazonEsRule(BaseMarketplaceRule):
    """Amazon.es rule: exact host match and allowlist canonicalization of product links."""

    domains: tuple[str, ...] = ("amazon.es",)
    store_name: str = "Amazon"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True

    def matches(self, domain: str) -> bool:
        """Match only amazon.es and www.amazon.es; subdomains are out of scope."""
        if not domain:
            return False
        clean = domain.lower().strip()
        if clean.startswith("www."):
            clean = clean[4:]
        return clean == "amazon.es"

    def clean_url(self, url: str) -> str:
        """Reduce a product link to https://www.amazon.es/dp/<ASIN> plus th/psc variant params."""
        try:
            parts = urlsplit((url or "").strip())
            host = (parts.hostname or "").lower()
            _ = parts.port  # raises ValueError on a malformed port -> generic cleanup
            if host not in _AMAZON_ES_HOSTS or parts.username or parts.password:
                return super().clean_url(url)
            match = _AMAZON_PRODUCT_PATH_RE.match(parts.path)
            if match is None:
                return super().clean_url(url)
            query = parse_qsl(parts.query, keep_blank_values=True)
        except ValueError:
            return super().clean_url(url)

        variant: dict[str, str] = {}
        for key, val in query:
            if key.lower() in _AMAZON_VARIANT_KEYS and key.lower() not in variant:
                variant[key.lower()] = val
        kept = [(k, variant[k]) for k in _AMAZON_VARIANT_KEYS if k in variant]
        removed = [key for key, _ in query if key.lower() not in variant]
        result = urlunsplit(
            ("https", "www.amazon.es", f"/dp/{match.group('asin')}", urlencode(kept), "")
        )
        if removed:
            logger.info(
                "Cleaned %d parameter(s) from Amazon.es URL",
                len(removed),
                extra={
                    "event": "marketplace_url_cleaned",
                    "url_domain": "amazon.es",
                    "removed_params_count": len(removed),
                    "removed_keys": removed,
                },
            )
        return result


_ALIEXPRESS_HOSTS = frozenset(
    {
        "aliexpress.com",
        "www.aliexpress.com",
        "ru.aliexpress.com",
        "aliexpress.ru",
        "www.aliexpress.ru",
    }
)
_ALIEXPRESS_PRODUCT_PATH_RE = re.compile(
    r"^/(?:item|i)/(?:[^/]+/)?(?P<pid>\d{8,20})\.html/?$", re.IGNORECASE
)
_ALIEXPRESS_VARIANT_KEYS = ("sku_id", "skuid")
_ALIEXPRESS_VARIANT_VALUE_RE = re.compile(r"^\d{1,20}$")


class AliExpressRule(BaseMarketplaceRule):
    """AliExpress rule: five exact hosts, allowlist canonicalization of product links."""

    domains: tuple[str, ...] = ("aliexpress.com", "ru.aliexpress.com", "aliexpress.ru")
    store_name: str = "AliExpress"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True

    def matches(self, domain: str) -> bool:
        """Match the listed domains exactly (after stripping ``www.``); no other subdomains."""
        if not domain:
            return False
        clean = domain.lower().strip()
        if clean.startswith("www."):
            clean = clean[4:]
        return clean in self.domains

    def matches_host(self, host: str) -> bool:
        """Accept only the five in-scope raw hosts."""
        return host.lower().strip() in _ALIEXPRESS_HOSTS

    def product_identity(self, url: str) -> str | None:
        """Return the numeric product id of an in-scope product link, else None."""
        try:
            parts = urlsplit((url or "").strip())
            host = (parts.hostname or "").lower()
            _ = parts.port  # raises ValueError on a malformed port
        except ValueError:
            return None
        if host not in _ALIEXPRESS_HOSTS or parts.username or parts.password:
            return None
        match = _ALIEXPRESS_PRODUCT_PATH_RE.match(parts.path)
        return match.group("pid") if match else None

    def clean_url(self, url: str) -> str:
        """Reduce a product link to https://www.aliexpress.com/item/<id>.html[?sku_id=<n>]."""
        pid = self.product_identity(url)
        if pid is None:
            return super().clean_url(url)
        query = parse_qsl(urlsplit(url.strip()).query, keep_blank_values=True)
        sku: str | None = None
        removed: list[str] = []
        for key, val in query:
            if (
                sku is None
                and key.lower() in _ALIEXPRESS_VARIANT_KEYS
                and _ALIEXPRESS_VARIANT_VALUE_RE.match(val)
            ):
                sku = val
            else:
                removed.append(key)
        result = urlunsplit(
            (
                "https",
                "www.aliexpress.com",
                f"/item/{pid}.html",
                urlencode([("sku_id", sku)]) if sku else "",
                "",
            )
        )
        if removed:
            logger.info(
                "Cleaned %d parameter(s) from AliExpress URL",
                len(removed),
                extra={
                    "event": "marketplace_url_cleaned",
                    "url_domain": "aliexpress",
                    "removed_params_count": len(removed),
                    "removed_keys": removed,
                },
            )
        return result


# Always-on rules, consulted before snapshot rules so an external rules file cannot drop them.
_BUILTIN_RULES: tuple[MarketplaceRule, ...] = (AmazonEsRule(), AliExpressRule())

_DEFAULT_RULES: tuple[MarketplaceRule, ...] = (
    OzonRule(),
    WildberriesRule(),
    YandexMarketRule(),
    AvitoRule(),
    MegamarketRule(),
)

_DEFAULT_SNAPSHOT = MarketplaceRulesSnapshot(
    tracking_prefixes=DEFAULT_TRACKING_PREFIXES,
    tracking_keys=frozenset(DEFAULT_TRACKING_KEYS),
    tracking_value_rules=DEFAULT_TRACKING_VALUE_RULES,
    rules=_DEFAULT_RULES,
    source="default",
)

_default_manager = MarketplaceRulesManager(
    default_snapshot=_DEFAULT_SNAPSHOT,
    rule_factory=ConfiguredMarketplaceRule.from_config,
)


def _raw_host(url_or_domain: str) -> str:
    """Return the lowercase host as written (``www.`` kept) for a link or bare domain."""
    text = url_or_domain.strip()
    if "://" not in text:
        return text.lower()
    try:
        return (urlsplit(text).hostname or "").lower()
    except ValueError:
        return ""


def _host_accepted(rule: object, raw_host: str) -> bool:
    """Apply the optional per-rule raw-host check; rules without it accept every host."""
    check = getattr(rule, "matches_host", None)
    return True if check is None else bool(check(raw_host))


class MarketplaceRegistry:
    """Registry for marketplace rules and domain-to-store lookup."""

    @classmethod
    def get_manager(cls) -> MarketplaceRulesManager:
        """Return the underlying rules manager."""
        return _default_manager

    @classmethod
    def configure(cls, path: str | Path | None) -> bool:
        """Configure external marketplace rules file and perform initial load."""
        return _default_manager.configure(path)

    @classmethod
    def reload(cls) -> bool:
        """Force reload of the configured marketplace rules file."""
        return _default_manager.reload()

    @classmethod
    def reload_if_changed(cls) -> bool:
        """Reload the configured marketplace rules file if its stat signature changed."""
        return _default_manager.reload_if_changed()

    @classmethod
    def reset_to_defaults(cls) -> None:
        """Reset registry state back to built-in default rules."""
        _default_manager.reset_to_defaults()

    @classmethod
    def register(cls, rule: MarketplaceRule) -> None:
        """Register a new marketplace rule."""
        _default_manager.register_extra_rule(rule)

    @classmethod
    def get_rule(cls, url_or_domain: str) -> MarketplaceRule | None:
        """Look up marketplace rule by URL or domain string."""
        if not url_or_domain:
            return None
        domain = extract_domain(url_or_domain)
        raw_host = _raw_host(url_or_domain)
        if domain is None:
            # Only a bare domain may stand in for itself; a raw link may carry credentials.
            if "://" in url_or_domain or "@" in url_or_domain:
                return None
            domain = url_or_domain.lower().strip()
        if domain.startswith("www."):
            domain = domain[4:]
        snapshot = _default_manager.get_snapshot()
        for rule in (*_BUILTIN_RULES, *snapshot.rules):
            if (
                isinstance(rule, (BaseMarketplaceRule, MarketplaceRule))
                and rule.matches(domain)
                and _host_accepted(rule, raw_host)
            ):
                logger.debug(
                    "Marketplace rule '%s' matched for domain %s",
                    rule.store_name,
                    domain,
                    extra={
                        "event": "marketplace_rule_matched",
                        "store_name": rule.store_name,
                        "url_domain": domain,
                    },
                )
                return rule
        return None

    @classmethod
    def clean_url(cls, url: str) -> str:
        """Normalize URL using matching rule or default cleaning."""
        rule = cls.get_rule(url)
        if rule is not None:
            return rule.clean_url(url)
        return clean_url(url)

    @classmethod
    def derive_store_name(cls, url_or_domain: str) -> str | None:
        """Determine store name from registered marketplace rules."""
        rule = cls.get_rule(url_or_domain)
        if rule is not None:
            return rule.store_name
        return None


__all__ = [
    "AliExpressRule",
    "AmazonEsRule",
    "AvitoRule",
    "BaseMarketplaceRule",
    "ConfiguredMarketplaceRule",
    "MarketplaceRegistry",
    "MarketplaceRule",
    "MegamarketRule",
    "OzonRule",
    "WildberriesRule",
    "YandexMarketRule",
    "clean_url",
]
