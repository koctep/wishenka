"""Marketplace registry and normalization rules for major e-commerce platforms."""

import logging
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable
from urllib.parse import (
    ParseResult,
    SplitResult,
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
    # When True matches() checks exact membership in domains without subdomain fallback.
    exact_domain_match: bool = False
    # When set, matches_host() and _parse_allowed_url() restrict raw hosts to this set.
    allowed_hosts: frozenset[str] | None = None

    def accepts_url(self, url: str) -> bool:
        """Allow rules to reject an otherwise matching URL authority."""
        return True

    def matches_host(self, host: str) -> bool:
        """Check the raw host (with ``www.``) of the link; by default every host is accepted."""
        if self.allowed_hosts is None:
            return True
        return host.lower().strip() in self.allowed_hosts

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
        if self.exact_domain_match:
            return False
        return any(clean.endswith("." + d) for d in self.domains)

    def _parse_allowed_url(
        self,
        url: str,
        *,
        parse_fn: Callable[[str], SplitResult | ParseResult] = urlsplit,
    ) -> SplitResult | ParseResult | None:
        """Parse URL, validate port and userinfo, and verify host against allowed_hosts."""
        try:
            parts = parse_fn((url or "").strip())
            host = (parts.hostname or "").lower()
            _ = parts.port  # raises ValueError on a malformed port
        except ValueError:
            return None
        if parts.username or parts.password:
            return None
        if self.allowed_hosts is not None and host not in self.allowed_hosts:
            return None
        return parts

    def _filter_variant_params(
        self,
        query: Sequence[tuple[str, str]],
        *,
        variant_keys: tuple[str, ...],
        canonical_key: str | None = None,
        value_validator: Callable[[str], object] | None = None,
        dedup_as_removed: bool = True,
        skip_once: tuple[str, str] | None = None,
    ) -> tuple[list[tuple[str, str]], list[str]]:
        """Filter query parameters to retained variant params and removed key names."""
        if canonical_key is None:
            selected: dict[str, str] = {}
            removed: list[str] = []
            for key, val in query:
                key_lower = key.lower()
                if (
                    key_lower in variant_keys
                    and key_lower not in selected
                    and (value_validator is None or value_validator(val))
                ):
                    selected[key_lower] = val
                    continue
                if not dedup_as_removed and key_lower in selected:
                    continue
                removed.append(key)
            kept = [(k, selected[k]) for k in variant_keys if k in selected]
            return kept, removed

        chosen: str | None = None
        removed_canonical: list[str] = []
        skipped = skip_once is None
        for key, val in query:
            key_lower = key.lower()
            if (
                chosen is None
                and key_lower in variant_keys
                and (value_validator is None or value_validator(val))
            ):
                chosen = val
            elif not skipped and (key_lower, val) == skip_once:
                skipped = True
            else:
                removed_canonical.append(key)
        kept = [(canonical_key, chosen)] if chosen is not None else []
        return kept, removed_canonical

    def _log_url_cleaned(
        self,
        removed: Sequence[str],
        *,
        url_domain: str,
        label: str | None = None,
    ) -> None:
        """Emit the marketplace_url_cleaned info log when parameters were removed."""
        if not removed:
            return
        removed_list = list(removed)
        logger.info(
            "Cleaned %d parameter(s) from %s URL",
            len(removed_list),
            label or self.store_name,
            extra={
                "event": "marketplace_url_cleaned",
                "url_domain": url_domain,
                "removed_params_count": len(removed_list),
                "removed_keys": removed_list,
            },
        )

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
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _AMAZON_ES_HOSTS

    def clean_url(self, url: str) -> str:
        """Reduce a product link to https://www.amazon.es/dp/<ASIN> plus th/psc variant params."""
        parts = self._parse_allowed_url(url)
        if parts is None:
            return super().clean_url(url)
        match = _AMAZON_PRODUCT_PATH_RE.match(parts.path)
        if match is None:
            return super().clean_url(url)
        query = parse_qsl(parts.query, keep_blank_values=True)
        kept, removed = self._filter_variant_params(
            query,
            variant_keys=_AMAZON_VARIANT_KEYS,
            dedup_as_removed=False,
        )
        result = urlunsplit(
            ("https", "www.amazon.es", f"/dp/{match.group('asin')}", urlencode(kept), "")
        )
        self._log_url_cleaned(removed, url_domain="amazon.es", label="Amazon.es")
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
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _ALIEXPRESS_HOSTS

    def _identify(self, url: str) -> tuple[str, str] | None:
        """Return (product id, raw query) for an in-scope product link, else None."""
        parts = self._parse_allowed_url(url)
        if parts is None:
            return None
        match = _ALIEXPRESS_PRODUCT_PATH_RE.match(parts.path)
        if match is None:
            return None
        return match.group("pid"), parts.query

    def product_identity(self, url: str) -> str | None:
        """Return the numeric product id of an in-scope product link, else None."""
        found = self._identify(url)
        return found[0] if found else None

    def clean_url(self, url: str) -> str:
        """Reduce a product link to https://www.aliexpress.com/item/<id>.html[?sku_id=<n>]."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        pid, raw_query = found
        query = parse_qsl(raw_query, keep_blank_values=True)
        kept, removed = self._filter_variant_params(
            query,
            variant_keys=_ALIEXPRESS_VARIANT_KEYS,
            canonical_key="sku_id",
            value_validator=_ALIEXPRESS_VARIANT_VALUE_RE.match,
        )
        result = urlunsplit(
            (
                "https",
                "www.aliexpress.com",
                f"/item/{pid}.html",
                urlencode(kept) if kept else "",
                "",
            )
        )
        self._log_url_cleaned(removed, url_domain="aliexpress")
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
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _TEMU_HOSTS

    def _identify(self, url: str) -> tuple[str, str | None, list[tuple[str, str]]] | None:
        """Return (product id, slug or None, query) for an in-scope product link.

        The slug is the safe user slug (possibly empty) for the slug form and None for the
        ``goods.html?goods_id=`` form. Returns None for anything else, including unsafe slugs.
        """
        parts = self._parse_allowed_url(url, parse_fn=urlparse)
        if parts is None:
            return None
        query = parse_qsl(parts.query, keep_blank_values=True)
        match = _TEMU_SLUG_PATH_RE.match(parts.path)
        if match:
            slug = match.group("slug")
            return (match.group("pid"), slug, query) if _temu_slug_is_safe(slug) else None
        if _TEMU_GOODS_PATH_RE.match(parts.path):
            for key, val in query:
                if key.lower() == "goods_id" and _TEMU_GOODS_ID_RE.fullmatch(val):
                    return val, None, query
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
        pid, slug, query = found
        kept, removed = self._filter_variant_params(
            query,
            variant_keys=_TEMU_VARIANT_KEYS,
            canonical_key="sku_id",
            value_validator=_TEMU_VARIANT_VALUE_RE.fullmatch,
            skip_once=("goods_id", pid) if slug is None else None,
        )
        if slug is None:
            path = "/goods.html"
            pairs = [("goods_id", pid), *kept]
        else:
            path = f"/{slug}-g-{pid}.html"
            pairs = kept
        result = urlunsplit(("https", "www.temu.com", path, urlencode(pairs), ""))
        self._log_url_cleaned(removed, url_domain="temu")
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
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _MIRAVIA_HOSTS

    def accepts_url(self, url: str) -> bool:
        if "://" not in url:
            return url.lower() in _MIRAVIA_HOSTS
        try:
            parts = urlsplit(url)
            return parts.netloc.lower() in _MIRAVIA_HOSTS
        except ValueError:
            return False

    def _identify(self, url: str) -> tuple[str, SplitResult, list[str], list[str]] | None:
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
        return identity, parts, kept, removed

    def product_identity(self, url: str) -> str | None:
        found = self._identify(url)
        return found[0] if found else None

    def clean_url(self, url: str) -> str:
        found = self._identify(url)
        if found is None:
            return url
        _, parts, kept, removed = found
        self._log_url_cleaned(removed, url_domain="miravia")
        return urlunsplit(
            (parts.scheme, parts.netloc.lower(), parts.path, "&".join(kept), parts.fragment)
        )


_BAD_PATH_RE = re.compile(r"\\|%(?![0-9A-Fa-f]{2})|%(?:[01][0-9A-Fa-f]|7[Ff])")
_ELCORTEINGLES_HOSTS = frozenset({"elcorteingles.es", "www.elcorteingles.es"})
_ELCORTEINGLES_VARIANT_KEYS = (
    "seller",
    "color",
    "talla",
    "size",
    "sku",
    "sku_id",
    "variant",
    "offer",
)
_ELCORTEINGLES_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
_ELCORTEINGLES_RETAIL_RE = re.compile(r"^A(?P<id>[0-9]{6,20})(?:-[A-Za-z0-9_.~%-]+)?\Z")
_ELCORTEINGLES_MP_RE = re.compile(r"^MP_(?P<id>[A-Za-z0-9_]{4,40})(?:-[A-Za-z0-9_.~%-]+)?\Z")
_ELCORTEINGLES_SUPER_RE = re.compile(r"^(?P<id>[0-9]{8,20})(?:-[A-Za-z0-9_.~%-]+)?\Z")


def _parse_safe_path_url(
    rule: BaseMarketplaceRule,
    url: str,
) -> tuple[list[str], bool, str] | None:
    """Validate URL safety and return (segments, trailing_slash, query) or None."""
    raw = (url or "").strip()
    if not raw or len(raw) > 4096 or not re.fullmatch(r"[\x21-\x7e]+", raw):
        return None
    parts = rule._parse_allowed_url(raw, parse_fn=urlparse)
    if (
        parts is None
        or parts.scheme not in {"http", "https"}
        or parts.port is not None
        or (isinstance(parts, ParseResult) and parts.params)
    ):
        return None
    path = parts.path
    if not path.startswith("/") or path == "/" or _BAD_PATH_RE.search(path):
        return None
    trailing_slash = path.endswith("/")
    trimmed = path[1:-1] if trailing_slash else path[1:]
    segments = trimmed.split("/")
    for segment in segments:
        if not segment:
            return None
        decoded = unquote_to_bytes(segment)
        if b".." in decoded or decoded == b"." or b"/" in decoded or b"\\" in decoded:
            return None
    return segments, trailing_slash, parts.query


class ElCorteInglesRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for El Corte Inglés."""

    domains: tuple[str, ...] = ("elcorteingles.es",)
    store_name: str = "El Corte Inglés"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _ELCORTEINGLES_HOSTS

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, trailing_slash, query_str = parsed
        last = segments[-1]
        pid: str | None = None
        if match := _ELCORTEINGLES_RETAIL_RE.fullmatch(last):
            pid = f"A{match.group('id')}"
        elif match := _ELCORTEINGLES_MP_RE.fullmatch(last):
            pid = f"MP_{match.group('id')}"
        elif segments[0].lower() == "supermercado" and (
            match := _ELCORTEINGLES_SUPER_RE.fullmatch(last)
        ):
            pid = f"SM:{match.group('id')}"
        if pid is None:
            return None
        normalized_path = "/" + "/".join(segments) + ("/" if trailing_slash else "")
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_ELCORTEINGLES_VARIANT_KEYS,
            value_validator=_ELCORTEINGLES_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.elcorteingles.es", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="elcorteingles")
        return result


_PCCOMPONENTES_HOSTS = frozenset({"pccomponentes.com", "www.pccomponentes.com"})
_PCCOMPONENTES_VARIANT_KEYS = (
    "offer",
    "offer_id",
    "seller",
    "seller_id",
    "variant",
    "sku",
    "sku_id",
    "color",
    "size",
    "talla",
    "config",
    "id",
)
_PCCOMPONENTES_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
_PCCOMPONENTES_CONFIG_ID_RE = re.compile(r"^(?P<id>[A-Za-z0-9_-]{4,64})\Z")
_PCCOMPONENTES_SLUG_RE = re.compile(r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+){2,}\Z")
_PCCOMPONENTES_NON_PRODUCT_SLUGS = frozenset(
    {
        "buscar",
        "search",
        "configurador",
        "ofertas",
        "carrito",
        "checkout",
        "login",
        "registro",
        "mi-cuenta",
        "ayuda",
        "soporte",
        "contacto",
        "blog",
        "quienes-somos",
        "condiciones",
        "privacidad",
        "cookies",
        "aviso-legal",
        "marcas",
        "vendedores",
        "outlet",
        "reacondicionados",
        "black-friday",
        "pc-days",
    }
)


class PcComponentesRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for PcComponentes."""

    domains: tuple[str, ...] = ("pccomponentes.com",)
    store_name: str = "PcComponentes"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _PCCOMPONENTES_HOSTS

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, trailing_slash, query_str = parsed
        pid: str | None = None
        if (
            len(segments) == 2
            and segments[0].lower() == "configurador"
            and (match := _PCCOMPONENTES_CONFIG_ID_RE.fullmatch(segments[1]))
        ):
            pid = f"cfg:{match.group('id')}"
        elif len(segments) == 1:
            slug = segments[0]
            if (
                slug.lower() not in _PCCOMPONENTES_NON_PRODUCT_SLUGS
                and _PCCOMPONENTES_SLUG_RE.fullmatch(slug)
            ):
                pid = f"slug:{slug.lower()}"
        if pid is None:
            return None
        normalized_path = "/" + "/".join(segments) + ("/" if trailing_slash else "")
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_PCCOMPONENTES_VARIANT_KEYS,
            value_validator=_PCCOMPONENTES_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(
            ("https", "www.pccomponentes.com", normalized_path, urlencode(kept), "")
        )
        self._log_url_cleaned(removed, url_domain="pccomponentes")
        return result


_MEDIAMARKT_HOSTS = frozenset({"mediamarkt.es", "www.mediamarkt.es"})
_MEDIAMARKT_PRODUCT_RE = re.compile(r"^(?:[A-Za-z0-9_.~%-]+-)?(?P<id>[0-9]{5,20})\.html\Z")
_MEDIAMARKT_VARIANT_KEYS = (
    "offerid",
    "offer_id",
    "offer",
    "sellerid",
    "seller_id",
    "seller",
    "sku",
    "sku_id",
    "model",
    "variant",
    "color",
    "size",
    "capacity",
    "id",
)
_MEDIAMARKT_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")


class MediaMarktRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for MediaMarkt."""

    domains: tuple[str, ...] = ("mediamarkt.es",)
    store_name: str = "MediaMarkt"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _MEDIAMARKT_HOSTS

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, trailing_slash, query_str = parsed
        if trailing_slash:
            return None
        is_es_product = (
            len(segments) == 3 and segments[0].lower() == "es" and segments[1].lower() == "product"
        )
        is_short_product = len(segments) == 2 and segments[0].lower() == "product"
        if not (is_es_product or is_short_product):
            return None
        match = _MEDIAMARKT_PRODUCT_RE.fullmatch(segments[-1])
        if match is None:
            return None
        pid = f"mm:{match.group('id')}"
        normalized_path = "/" + "/".join(segments)
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_MEDIAMARKT_VARIANT_KEYS,
            value_validator=_MEDIAMARKT_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.mediamarkt.es", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="mediamarkt")
        return result


_DECATHLON_HOSTS = frozenset({"decathlon.es", "www.decathlon.es"})
_DECATHLON_SLUG_RE = re.compile(r"[A-Za-z0-9_.~%-]+")
_DECATHLON_PRODUCT_RE = re.compile(r"R-p-(?P<id>[A-Za-z0-9_-]{4,32})")
_DECATHLON_NEW_ID_RE = re.compile(r"(?P<id>\d{4,16})")
_DECATHLON_NEW_VARIANT_RE = re.compile(r"[cC](?P<variant>\d{1,8})")
_DECATHLON_VARIANT_KEYS = (
    "mc",
    "c",
    "talla",
    "size",
    "color",
    "variant",
    "sku",
    "sku_id",
    "offer",
    "offer_id",
    "seller",
    "seller_id",
    "id",
)
_DECATHLON_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")


class DecathlonRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for Decathlon."""

    domains: tuple[str, ...] = ("decathlon.es",)
    store_name: str = "Decathlon"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _DECATHLON_HOSTS

    @staticmethod
    def _extract_pid(tail: list[str]) -> str | None:
        """Extract canonical product identity from segments following `/es/p` or `/p`."""
        if len(tail) not in (2, 3):
            return None
        if _DECATHLON_SLUG_RE.fullmatch(tail[0]) is None:
            return None
        if len(tail) == 3 and tail[1] == "_":
            match = _DECATHLON_PRODUCT_RE.fullmatch(tail[2])
            return f"dec:{match.group('id')}" if match is not None else None
        id_match = _DECATHLON_NEW_ID_RE.fullmatch(tail[1])
        if id_match is None:
            return None
        pid = f"dec:{id_match.group('id')}"
        if len(tail) == 2:
            return pid
        var_match = _DECATHLON_NEW_VARIANT_RE.fullmatch(tail[2])
        if var_match is None:
            return None
        return f"{pid}:c{var_match.group('variant')}"

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, trailing_slash, query_str = parsed
        if trailing_slash:
            return None
        if len(segments) >= 2 and segments[0].lower() == "es" and segments[1].lower() == "p":
            tail = segments[2:]
        elif segments and segments[0].lower() == "p":
            tail = segments[1:]
        else:
            return None
        pid = self._extract_pid(tail)
        if pid is None:
            return None
        normalized_path = "/" + "/".join(segments)
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_DECATHLON_VARIANT_KEYS,
            value_validator=_DECATHLON_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.decathlon.es", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="decathlon")
        return result


_IKEA_HOSTS = frozenset({"ikea.com", "www.ikea.com"})
_IKEA_PRODUCT_RE = re.compile(r"(?:[A-Za-z0-9_.~%-]+-)?(?P<id>[sS]?\d{8})")
_IKEA_VARIANT_KEYS = (
    "variant",
    "color",
    "colour",
    "size",
    "talla",
    "sku",
    "sku_id",
    "article",
    "offer",
    "offer_id",
    "id",
)
_IKEA_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")


class IkeaRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for IKEA Spain (ikea.com/es/es)."""

    domains: tuple[str, ...] = ("ikea.com",)
    store_name: str = "IKEA"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _IKEA_HOSTS

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, _, query_str = parsed
        if not (
            len(segments) == 4
            and segments[0].lower() == "es"
            and segments[1].lower() == "es"
            and segments[2].lower() == "p"
        ):
            return None
        match = _IKEA_PRODUCT_RE.fullmatch(segments[3])
        if match is None:
            return None
        pid = f"ikea:{match.group('id').lower()}"
        normalized_path = f"/es/es/p/{segments[3]}/"
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_IKEA_VARIANT_KEYS,
            value_validator=_IKEA_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.ikea.com", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="ikea")
        return result


_ZARA_HOSTS = frozenset({"zara.com", "www.zara.com"})
_ZARA_ES_LANGS = frozenset({"es", "en", "ca", "gl", "eu"})
_ZARA_PRODUCT_RE = re.compile(r"(?:[A-Za-z0-9_.~%-]+-)?p(?P<id>[0-9]{6,12})\.html")
_ZARA_VARIANT_KEYS = ("v1", "variant", "color", "colour", "size", "talla", "sku", "sku_id")
_ZARA_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")


class ZaraRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for Zara Spain (zara.com/es)."""

    domains: tuple[str, ...] = ("zara.com",)
    store_name: str = "Zara"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _ZARA_HOSTS

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, trailing_slash, query_str = parsed
        if trailing_slash:
            return None
        if not (
            len(segments) == 3
            and segments[0].lower() == "es"
            and segments[1].lower() in _ZARA_ES_LANGS
        ):
            return None
        match = _ZARA_PRODUCT_RE.fullmatch(segments[2])
        if match is None:
            return None
        pid = f"zara:{match.group('id')}"
        normalized_path = f"/es/{segments[1].lower()}/{segments[2]}"
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_ZARA_VARIANT_KEYS,
            value_validator=_ZARA_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.zara.com", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="zara")
        return result


_ZALANDO_HOSTS = frozenset({"zalando.es", "www.zalando.es"})
_ZALANDO_PRODUCT_RE = re.compile(
    r"(?:[A-Za-z0-9_.~%-]+-)?"
    r"(?P<id>(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{6,12}-"
    r"(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{2,4})\.html"
)
_ZALANDO_VARIANT_KEYS = (
    "size",
    "talla",
    "color",
    "colour",
    "variant",
    "sku",
    "offer",
    "offer_id",
)
_ZALANDO_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")


class ZalandoRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for Zalando Spain (zalando.es)."""

    domains: tuple[str, ...] = ("zalando.es",)
    store_name: str = "Zalando"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _ZALANDO_HOSTS

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, trailing_slash, query_str = parsed
        if trailing_slash or len(segments) != 1:
            return None
        match = _ZALANDO_PRODUCT_RE.fullmatch(segments[0])
        if match is None:
            return None
        pid = f"zalando:{match.group('id').lower()}"
        normalized_path = f"/{segments[0]}"
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_ZALANDO_VARIANT_KEYS,
            value_validator=_ZALANDO_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.zalando.es", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="zalando")
        return result


_LEGO_HOSTS = frozenset({"lego.com", "www.lego.com"})
_LEGO_PRODUCT_RE = re.compile(
    r"(?:[A-Za-z0-9_.~%-]+-)?(?P<id>(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{4,8})"
)
_LEGO_VARIANT_KEYS = ("variant", "sku", "id", "offer", "offer_id", "color", "colour")
_LEGO_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")


class LegoRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for LEGO Spain (lego.com/es-es)."""

    domains: tuple[str, ...] = ("lego.com",)
    store_name: str = "LEGO"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _LEGO_HOSTS

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, _, query_str = parsed
        if not (
            len(segments) == 3
            and segments[0].lower() == "es-es"
            and segments[1].lower() == "product"
        ):
            return None
        match = _LEGO_PRODUCT_RE.fullmatch(segments[2])
        if match is None:
            return None
        pid = f"lego:{match.group('id').lower()}"
        normalized_path = f"/es-es/product/{segments[2]}"
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_LEGO_VARIANT_KEYS,
            value_validator=_LEGO_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.lego.com", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="lego")
        return result


_APPLE_HOSTS = frozenset({"apple.com", "www.apple.com"})
_APPLE_PART_RE = re.compile(r"(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9_-]{4,16}")
_APPLE_PART_REV_RE = re.compile(r"[A-Za-z0-9]{1,3}")
_APPLE_SLUG_RE = re.compile(r"[A-Za-z0-9._~%,-]{1,160}")
_APPLE_BUY_FAMILY_RE = re.compile(r"buy-[a-z0-9-]{2,32}")
_APPLE_VARIANT_KEYS = (
    "product",
    "step",
    "option",
    "part",
    "sku",
    "variant",
    "model",
    "color",
    "colour",
    "finish",
    "storage",
    "capacity",
    "memory",
    "size",
    "connectivity",
    "case",
    "band",
)
_APPLE_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.,/+ -]{1,96}")


class AppleRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for Apple Spain (apple.com/es)."""

    domains: tuple[str, ...] = ("apple.com",)
    store_name: str = "Apple"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _APPLE_HOSTS

    def _identify_product(self, segments: list[str]) -> tuple[str, str] | None:
        """Identify /es/shop/product/<part>[/<rev>][/<slug>] and return (pid, path)."""
        part = segments[3]
        if _APPLE_PART_RE.fullmatch(part) is None:
            return None
        if len(segments) == 4:
            return f"apple:product:{part.lower()}", f"/es/shop/product/{part}"
        if len(segments) == 5:
            fifth = segments[4]
            if _APPLE_PART_REV_RE.fullmatch(fifth) is not None:
                pid = f"apple:product:{part.lower()}/{fifth.lower()}"
            elif _APPLE_SLUG_RE.fullmatch(fifth) is not None:
                pid = f"apple:product:{part.lower()}"
            else:
                return None
            return pid, f"/es/shop/product/{part}/{fifth}"
        if len(segments) == 6:
            rev, slug = segments[4], segments[5]
            if _APPLE_PART_REV_RE.fullmatch(rev) is None or _APPLE_SLUG_RE.fullmatch(slug) is None:
                return None
            return (
                f"apple:product:{part.lower()}/{rev.lower()}",
                f"/es/shop/product/{part}/{rev}/{slug}",
            )
        return None

    def _identify_buy(self, family: str, segments: list[str]) -> tuple[str, str] | None:
        """Identify /es/shop/buy-<family>/<model>[/<config>] and return (pid, path)."""
        if len(segments) == 4:
            model = segments[3]
            if _APPLE_SLUG_RE.fullmatch(model) is None:
                return None
            return f"apple:{family}:{model.lower()}", f"/es/shop/{family}/{model}"
        if len(segments) == 5:
            model, config = segments[3], segments[4]
            if _APPLE_SLUG_RE.fullmatch(model) is None or _APPLE_SLUG_RE.fullmatch(config) is None:
                return None
            return (
                f"apple:{family}:{model.lower()}/{config.lower()}",
                f"/es/shop/{family}/{model}/{config}",
            )
        return None

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, _, query_str = parsed
        if not (
            len(segments) >= 4 and segments[0].lower() == "es" and segments[1].lower() == "shop"
        ):
            return None
        section = segments[2].lower()
        if section == "product":
            identified = self._identify_product(segments)
        elif _APPLE_BUY_FAMILY_RE.fullmatch(section) is not None:
            identified = self._identify_buy(section, segments)
        else:
            return None
        if identified is None:
            return None
        pid, normalized_path = identified
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_APPLE_VARIANT_KEYS,
            value_validator=_APPLE_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.apple.com", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="apple")
        return result


_CARREFOUR_HOSTS = frozenset({"carrefour.es", "www.carrefour.es"})
_CARREFOUR_NON_PRODUCT_PREFIXES = frozenset(
    {
        "carrito",
        "checkout",
        "mi-cuenta",
        "login",
        "registro",
        "buscar",
        "tiendas",
        "club-carrefour",
    }
)
_CARREFOUR_SLUG_RE = re.compile(r"[A-Za-z0-9._~%,-]{1,160}")
_CARREFOUR_R_ID_RE = re.compile(r"R-[A-Za-z0-9_-]{3,64}", re.IGNORECASE)
_CARREFOUR_VC4A_ID_RE = re.compile(r"VC4A[A-Za-z0-9_-]{1,64}", re.IGNORECASE)
_CARREFOUR_NUM_ID_RE = re.compile(r"(?=[A-Za-z0-9_-]*[0-9])[A-Za-z0-9_-]{5,32}")
_CARREFOUR_VARIANT_KEYS = (
    "offer",
    "offer_id",
    "seller",
    "seller_id",
    "variant",
    "sku",
    "sku_id",
    "color",
    "colour",
    "size",
    "talla",
    "capacity",
)
_CARREFOUR_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")


class CarrefourRule(BaseMarketplaceRule):
    """Product recognition and tracking cleanup for Carrefour Spain (carrefour.es)."""

    domains: tuple[str, ...] = ("carrefour.es",)
    store_name: str = "Carrefour"
    store_icon_url: str | None = None
    store_name_overrides_page: bool = True
    strict_pricing: bool = True
    requires_product_url: bool = True
    exact_domain_match: bool = True
    allowed_hosts: frozenset[str] | None = _CARREFOUR_HOSTS

    def _identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
        """Return (product id, normalized path, query tuples) for an in-scope product link."""
        parsed = _parse_safe_path_url(self, url)
        if parsed is None:
            return None
        segments, _, query_str = parsed
        if len(segments) < 3 or segments[-1].lower() != "p":
            return None
        if segments[0].lower() in _CARREFOUR_NON_PRODUCT_PREFIXES:
            return None
        if any(_CARREFOUR_SLUG_RE.fullmatch(seg) is None for seg in segments[:-2]):
            return None
        raw_id = segments[-2]
        if (
            _CARREFOUR_R_ID_RE.fullmatch(raw_id) is None
            and _CARREFOUR_VC4A_ID_RE.fullmatch(raw_id) is None
            and _CARREFOUR_NUM_ID_RE.fullmatch(raw_id) is None
        ):
            return None
        pid = f"carrefour:{raw_id.lower()}"
        normalized_path = "/" + "/".join(segments[:-1]) + "/p"
        return pid, normalized_path, parse_qsl(query_str, keep_blank_values=True)

    def _filter_variants(
        self, query: list[tuple[str, str]]
    ) -> tuple[list[tuple[str, str]], list[str]]:
        return self._filter_variant_params(
            query,
            variant_keys=_CARREFOUR_VARIANT_KEYS,
            value_validator=_CARREFOUR_VARIANT_VAL_RE.fullmatch,
            dedup_as_removed=True,
        )

    def product_identity(self, url: str) -> str | None:
        """Return product id (with retained variant params) for an in-scope product link."""
        found = self._identify(url)
        if found is None:
            return None
        pid, _, query = found
        kept, _ = self._filter_variants(query)
        return f"{pid}?{urlencode(kept)}" if kept else pid

    def clean_url(self, url: str) -> str:
        """Normalize an in-scope product URL and strip tracking/noise query parameters."""
        found = self._identify(url)
        if found is None:
            return super().clean_url(url)
        _, normalized_path, query = found
        kept, removed = self._filter_variants(query)
        result = urlunsplit(("https", "www.carrefour.es", normalized_path, urlencode(kept), ""))
        self._log_url_cleaned(removed, url_domain="carrefour")
        return result


# Always-on rules, consulted before snapshot rules so an external rules file cannot drop them.
_BUILTIN_RULES: tuple[MarketplaceRule, ...] = (
    AmazonEsRule(),
    AliExpressRule(),
    TemuRule(),
    MiraviaRule(),
    ElCorteInglesRule(),
    PcComponentesRule(),
    MediaMarktRule(),
    DecathlonRule(),
    IkeaRule(),
    ZaraRule(),
    ZalandoRule(),
    LegoRule(),
    AppleRule(),
    CarrefourRule(),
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
    "AppleRule",
    "AvitoRule",
    "BaseMarketplaceRule",
    "CarrefourRule",
    "ConfiguredMarketplaceRule",
    "DecathlonRule",
    "ElCorteInglesRule",
    "IkeaRule",
    "LegoRule",
    "MarketplaceRegistry",
    "MarketplaceRule",
    "MediaMarktRule",
    "MegamarketRule",
    "MiraviaRule",
    "OzonRule",
    "PcComponentesRule",
    "TemuRule",
    "WildberriesRule",
    "YandexMarketRule",
    "ZalandoRule",
    "ZaraRule",
    "clean_url",
]
