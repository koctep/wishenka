"""Marketplace registry and normalization rules for major e-commerce platforms."""

import logging
import re
from pathlib import Path
from typing import Protocol, runtime_checkable
from urllib.parse import (
    parse_qsl,
    unquote_plus,
    unquote_to_bytes,
    urlencode,
    urlparse,
    urlsplit,
    urlunsplit,
)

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
    # When True ambiguous thousand/decimal formats are dropped instead of parsed.
    strict_number_format: bool = False
    # When True all offers in structured data must agree on a single currency.
    strict_offer_currencies: bool = False
    # When True extracted offer pricing must be bound to the requested product.
    require_bound_offer: bool = False

    def accepts_url(self, url: str) -> bool:
        """Allow rules to reject an otherwise matching URL authority."""
        return True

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


_TEMU_HOSTS = frozenset({"temu.com", "www.temu.com"})
# Optional leading locale segment ("fr/", "pt-br/"). Used inside the path regexes below.
_TEMU_LOCALE = r"(?:[a-z]{2}(?:-[a-z]{2,3})?/)?"
# Digit classes are spelled [0-9] (not \d): \d also matches Arabic-Indic and fullwidth digits.
# Path regexes end with \Z (not $): "$" also matches before a trailing newline (e.g. "%0A").
# Slug form: /[<locale>/]<slug>-g-<id>.html. The slug (possibly empty) is captured raw and
# checked by _temu_slug_is_safe before it may reach a stored/fetched URL.
_TEMU_SLUG_PATH_RE = re.compile(
    rf"^/{_TEMU_LOCALE}(?P<slug>[^/]*)-g-(?P<pid>[0-9]{{8,20}})\.html/?\Z", re.IGNORECASE
)
# Query form: /[<locale>/]goods.html?goods_id=<id>; the id is checked with fullmatch.
_TEMU_GOODS_PATH_RE = re.compile(rf"^/{_TEMU_LOCALE}goods\.html/?\Z", re.IGNORECASE)
_TEMU_GOODS_ID_RE = re.compile(r"[0-9]{8,20}")
_TEMU_VARIANT_KEYS = ("sku_id", "skuid")
# Matched with fullmatch, so no anchors are needed.
_TEMU_VARIANT_VALUE_RE = re.compile(r"[0-9]{1,20}")
# Conservative slug alphabet: unreserved characters plus "%" (escapes validated separately).
_TEMU_SLUG_MAX_LEN = 200
_TEMU_SLUG_RE = re.compile(rf"[A-Za-z0-9_.~%-]{{0,{_TEMU_SLUG_MAX_LEN}}}")
_TEMU_BAD_PCT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")
_TEMU_UNRESERVED_BYTES = frozenset(
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~"
)


def _temu_slug_is_safe(slug: str) -> bool:
    """Return True if a slug may be copied into a stored/fetched URL.

    Only ``[A-Za-z0-9_.~%-]`` (max 200 chars) and no ``..``. Every ``%XX`` must be well formed
    and the escaped bytes must form valid UTF-8 where each escaped ASCII byte is unreserved
    (so controls, space, ``/``, backslash, ``%`` and other specials are rejected).
    """
    if not _TEMU_SLUG_RE.fullmatch(slug) or ".." in slug or _TEMU_BAD_PCT_RE.search(slug):
        return False
    if "%" not in slug:
        return True
    raw = unquote_to_bytes(slug)
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return all(byte >= 0x80 or byte in _TEMU_UNRESERVED_BYTES for byte in raw)


class TemuRule(BaseMarketplaceRule):
    """Temu rule: two exact hosts, allowlist canonicalization of product links.

    Accepted product links (host ``temu.com`` or ``www.temu.com``, optional locale prefix such
    as ``fr/`` or ``pt-br/``): ``/<slug>-g-<id>.html`` (slug may be empty, must be safe) and
    ``/goods.html?goods_id=<id>``, where ``<id>`` is 8-20 ASCII digits (non-ASCII digits are
    rejected). The user's own path form and slug are kept; only tracking is stripped.
    """

    domains: tuple[str, ...] = ("temu.com",)
    store_name: str = "Temu"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True

    def matches(self, domain: str) -> bool:
        """Match only temu.com and www.temu.com; other subdomains are out of scope."""
        if not domain:
            return False
        clean = domain.lower().strip()
        if clean.startswith("www."):
            clean = clean[4:]
        return clean in self.domains

    def matches_host(self, host: str) -> bool:
        """Accept only the two in-scope raw hosts."""
        return host.lower().strip() in _TEMU_HOSTS

    def _identify(self, url: str) -> tuple[str, str | None] | None:
        """Return (product id, slug or None) for an in-scope product link.

        The slug is the safe user slug (possibly empty) for the slug form and None for the
        ``goods.html?goods_id=`` form. Returns None for anything else, including unsafe slugs.
        """
        try:
            parts = urlparse((url or "").strip())
            host = (parts.hostname or "").lower()
            _ = parts.port  # raises ValueError on a malformed port
            query = parse_qsl(parts.query, keep_blank_values=True)
        except ValueError:
            return None
        if host not in _TEMU_HOSTS or parts.username or parts.password:
            return None
        match = _TEMU_SLUG_PATH_RE.match(parts.path)
        if match:
            slug = match.group("slug")
            return (match.group("pid"), slug) if _temu_slug_is_safe(slug) else None
        if _TEMU_GOODS_PATH_RE.match(parts.path):
            for key, val in query:
                if key.lower() == "goods_id" and _TEMU_GOODS_ID_RE.fullmatch(val):
                    return val, None
        return None

    def product_identity(self, url: str) -> str | None:
        """Return the numeric product id of an in-scope product link, else None."""
        found = self._identify(url)
        return found[0] if found else None

    def clean_url(self, url: str) -> str:
        """Strip tracking from a product link, keeping the user's path form and slug.

        Slug form gives ``https://www.temu.com/<slug>-g-<id>.html[?sku_id=<n>]`` (locale
        dropped); the query form gives
        ``https://www.temu.com/goods.html?goods_id=<id>[&sku_id=<n>]``. The first
        ``sku_id``/``skuId`` made of 1-20 ASCII digits is kept as ``sku_id``; all other
        parameters are dropped and logged by key name only. Non-product links and links with an
        unsafe slug get the generic cleanup.
        """
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        pid, slug = found
        query = parse_qsl(urlparse(url.strip()).query, keep_blank_values=True)
        sku: str | None = None
        removed: list[str] = []
        id_used = slug is not None  # the slug form has no goods_id to keep
        for key, val in query:
            if (
                sku is None
                and key.lower() in _TEMU_VARIANT_KEYS
                and _TEMU_VARIANT_VALUE_RE.fullmatch(val)
            ):
                sku = val
            elif not id_used and key.lower() == "goods_id" and val == pid:
                id_used = True
            else:
                removed.append(key)
        if slug is None:
            path = "/goods.html"
            pairs = [("goods_id", pid)]
        else:
            path = f"/{slug}-g-{pid}.html"
            pairs = []
        if sku:
            pairs.append(("sku_id", sku))
        result = urlunsplit(("https", "www.temu.com", path, urlencode(pairs), ""))
        if removed:
            logger.info(
                "Cleaned %d parameter(s) from Temu URL",
                len(removed),
                extra={
                    "event": "marketplace_url_cleaned",
                    "url_domain": "temu",
                    "removed_params_count": len(removed),
                    "removed_keys": removed,
                },
            )
        return result


_MIRAVIA_HOSTS = frozenset({"miravia.es", "www.miravia.es"})
_MIRAVIA_ITEM = re.compile(r"(?:[A-Za-z0-9_.~%-]*-)?i([0-9]{6,20})(?:-s([0-9]{1,20}))?\.html")
_MIRAVIA_QUERY = re.compile(r"[A-Za-z0-9_.~%+:,=@/-]{1,512}")
_MIRAVIA_BAD_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})|%(?:[01][0-9A-Fa-f]|7[Ff])")


class MiraviaRule(BaseMarketplaceRule):
    """Conservative product recognition and tracking cleanup for Miravia Spain."""

    domains: tuple[str, ...] = ("miravia.es",)
    store_name: str = "Miravia"
    store_name_overrides_page = True
    strict_pricing = True
    strict_number_format = True
    strict_offer_currencies = True
    require_bound_offer = True
    requires_product_url = True

    def matches(self, domain: str) -> bool:
        return domain.lower().strip().removeprefix("www.") == "miravia.es"

    def matches_host(self, host: str) -> bool:
        return host.lower().strip() in _MIRAVIA_HOSTS

    def accepts_url(self, url: str) -> bool:
        if "://" not in url:
            return url.lower() in _MIRAVIA_HOSTS
        try:
            parts = urlsplit(url)
            return parts.netloc.lower() in _MIRAVIA_HOSTS
        except ValueError:
            return False

    def _identify(self, url: str) -> tuple[str, list[str], list[str]] | None:
        raw = url or ""
        if len(raw) > 4096 or not re.fullmatch(r"[\x21-\x7e]+", raw):
            return None
        try:
            parts = urlsplit(raw)
        except ValueError:
            return None
        if parts.scheme not in {"http", "https"} or parts.netloc.lower() not in _MIRAVIA_HOSTS:
            return None
        segments = parts.path.removeprefix("/").split("/")
        if not parts.path.startswith("/") or not 1 <= len(segments) <= 3:
            return None
        if any(
            not s
            or not _temu_slug_is_safe(s)
            or b".." in unquote_to_bytes(s)
            or unquote_to_bytes(s) == b"."
            for s in segments
        ):
            return None
        match = _MIRAVIA_ITEM.fullmatch(segments[-1])
        if match is None:
            return None
        kept: list[str] = []
        removed: list[str] = []
        for segment in parts.query.split("&"):
            if not segment:
                continue
            key = segment.partition("=")[0]
            decoded = unquote_plus(key).lower()
            if decoded.startswith("utm_") or decoded in {"gclid", "fbclid"}:
                removed.append(key)
            elif not _MIRAVIA_QUERY.fullmatch(segment) or _MIRAVIA_BAD_ESCAPE.search(segment):
                return None
            else:
                kept.append(segment)
        if sum(map(len, kept)) > 2048:
            return None
        identity = repr((match.group(1), match.group(2), tuple(kept), parts.fragment))
        return identity, kept, removed

    def product_identity(self, url: str) -> str | None:
        found = self._identify(url)
        return found[0] if found else None

    def clean_url(self, url: str) -> str:
        found = self._identify(url)
        if found is None:
            return url
        _, kept, removed = found
        parts = urlsplit(url)
        if removed:
            logger.info(
                "Cleaned %d parameter(s) from Miravia URL",
                len(removed),
                extra={
                    "event": "marketplace_url_cleaned",
                    "url_domain": "miravia",
                    "removed_params_count": len(removed),
                    "removed_keys": removed,
                },
            )
        return urlunsplit(
            (parts.scheme, parts.netloc.lower(), parts.path, "&".join(kept), parts.fragment)
        )


# Always-on rules, consulted before snapshot rules so an external rules file cannot drop them.
_BUILTIN_RULES: tuple[MarketplaceRule, ...] = (
    AmazonEsRule(),
    AliExpressRule(),
    TemuRule(),
    MiraviaRule(),
)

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
                and getattr(rule, "accepts_url", lambda _: True)(url_or_domain)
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
    "MiraviaRule",
    "OzonRule",
    "TemuRule",
    "WildberriesRule",
    "YandexMarketRule",
    "clean_url",
]
