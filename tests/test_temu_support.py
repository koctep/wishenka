"""Automated failing repro for WISHENKA-412: Temu link parsing support.

Offline only: cassettes and inline HTML, DNS is stubbed per host, no live network.
Literal "before" values (out-of-scope hosts, other stores, guards) were measured on the
unmodified code and are pinned here verbatim. The cassettes are synthetic, hand-written
fixtures (the real site is bot-protected and was never requested).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from wishenka.currency import DEFAULT_CURRENCY
from wishenka.items import fetcher as fetcher_module
from wishenka.items import marketplaces as marketplaces_module
from wishenka.items.cassettes import Cassette, cassette_replay_routes
from wishenka.items.exceptions import SSRFBlockedError, SSRFError
from wishenka.items.fetcher import PreviewTransportConfig, offline_replay_route
from wishenka.items.marketplaces import BaseMarketplaceRule, MarketplaceRegistry
from wishenka.items.models import ExtractedMetadata
from wishenka.items.parser import HtmlMetadataExtractor, derive_store_name
from wishenka.items.preview_cache import CacheEntry, PreviewCache
from wishenka.items.schemas import ItemPreviewDTO
from wishenka.items.service import CHALLENGE_SIGNATURES, ItemPreviewService
from wishenka.items.ssrf import clear_dns_cache, resolve_and_validate_host

pytestmark = pytest.mark.timeout(15)

CASSETTES_DIR = Path(__file__).resolve().parent / "cassettes" / "marketplaces"
PID = "601099512345678"
OTHER_PID = "601099512345679"
SKU = "17592186044416"
SLUG = "some-product-name"
# Empty-slug link: valid input that canonicalizes to itself (the user's own form is kept).
CANON = f"https://www.temu.com/-g-{PID}.html"
CANON_SKU = f"{CANON}?sku_id={SKU}"
# Slug link: the user's slug text is kept, the locale segment is dropped.
CANON_SLUG = f"https://www.temu.com/{SLUG}-g-{PID}.html"
CANON_SLUG_SKU = f"{CANON_SLUG}?sku_id={SKU}"
# goods.html form: kept as is (no slug to keep), parameter order goods_id then sku_id.
CANON_GOODS = f"https://www.temu.com/goods.html?goods_id={PID}"
CANON_GOODS_SKU = f"{CANON_GOODS}&sku_id={SKU}"
IN_SCOPE_HOSTS = ("temu.com", "www.temu.com")

# Hosts the dedicated DNS patch treats as public. Literal IPs (127.0.0.1) are NOT here: they go
# to the real SSRF resolver, so the redirect-to-loopback tests really exercise the block.
_PUBLIC_HOSTS = frozenset(
    {
        *IN_SCOPE_HOSTS,
        "m.temu.com",
        "share.temu.com",
        "plain.example",
        "ozon.ru",
        "www.ozon.ru",
    }
)

HTML_HEADERS = {"content-type": "text/html; charset=utf-8"}


@pytest.fixture(autouse=True)
def _offline_dns(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Per-host DNS stub: public hosts -> 8.8.8.8; literal IPs use the real SSRF check."""
    unexpected: list[str] = []

    async def resolve(host: str, port: int = 80) -> list[str]:
        if host in _PUBLIC_HOSTS:
            return ["8.8.8.8"]
        if host.replace(".", "").isdigit() or ":" in host:
            return await resolve_and_validate_host(host, port)
        unexpected.append(host)
        raise SSRFError(f"unexpected DNS lookup in offline test: {host}")

    monkeypatch.setattr("wishenka.items.fetcher.resolve_and_validate_host", resolve)
    clear_dns_cache()
    yield
    assert unexpected == []


@pytest.fixture(autouse=True)
def _reset_registry() -> Iterator[None]:
    yield
    MarketplaceRegistry.reset_to_defaults()


Responses = Mapping[str, tuple[int, Mapping[str, str], bytes]]


def _config(responses: Responses) -> PreviewTransportConfig:
    return PreviewTransportConfig(default=offline_replay_route(responses), mounts={})


def _ok(html: str) -> tuple[int, Mapping[str, str], bytes]:
    return (200, HTML_HEADERS, html.encode())


def _redirect(target: str) -> tuple[int, Mapping[str, str], bytes]:
    return (302, {"location": target}, b"")


def _ld(offers: Any, name: str = "Test product") -> str:
    data = {"@type": "Product", "name": name, "offers": offers}
    return (
        '<html><head><script type="application/ld+json">'
        f"{json.dumps(data)}</script></head><body></body></html>"
    )


def _og(price: str | None, currency: str | None = None) -> str:
    html = '<html><head><meta property="og:title" content="Test product">'
    if price is not None:
        html += f'<meta property="product:price:amount" content="{price}">'
    if currency is not None:
        html += f'<meta property="product:price:currency" content="{currency}">'
    return html + "</head><body></body></html>"


def _page(title: str = "Target product") -> str:
    """Normal product page with OpenGraph and a JSON-LD price (used as a redirect target)."""
    return (
        f'<html><head><meta property="og:title" content="{title}">'
        '<meta property="og:image" content="https://img.kwcdn.com/product/open/target.jpg">'
        '<script type="application/ld+json">{"@type":"Product","name":"'
        + title
        + '","offers":{"price":"12.34","priceCurrency":"USD"}}</script></head></html>'
    )


def _extract(html: str, url: str = CANON) -> ExtractedMetadata:
    return HtmlMetadataExtractor.extract(html, url)


async def _preview(raw: str, responses: Responses) -> Any:
    return await ItemPreviewService().fetch_preview(raw, routes=_config(responses))


# 1. Hosts and scope ----------------------------------------------------------


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
def test_in_scope_hosts_have_rule_and_store_name(host: str) -> None:
    url = f"https://{host}/-g-{PID}.html"
    assert MarketplaceRegistry.get_rule(url) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "Temu"
    assert derive_store_name(url) == "Temu"


@pytest.mark.parametrize("domain", ["temu.com", "www.temu.com"])
def test_bare_domain_finds_rule(domain: str) -> None:
    assert MarketplaceRegistry.get_rule(domain) is not None


def test_in_scope_host_set_is_exactly_two_hosts() -> None:
    candidates = [
        "temu.com",
        "www.temu.com",
        "m.temu.com",
        "es.temu.com",
        "eu.temu.com",
        "share.temu.com",
        "www.m.temu.com",
        "www.www.temu.com",
        "temu.es",
        "temu.co.uk",
        "temu.to",
        "notemu.com",
        "temu.com.evil.example",
    ]
    matched = {
        host
        for host in candidates
        if MarketplaceRegistry.get_rule(f"https://{host}/-g-{PID}.html") is not None
    }
    assert matched == set(IN_SCOPE_HOSTS)


# 2. Out-of-scope guard (green before and after, literals measured on unmodified code) ----

# Host -> literal wishenka.items.parser.derive_store_name(url) on unmodified code.
OUT_OF_SCOPE = {
    "m.temu.com": "m.temu.com",
    "www.m.temu.com": "m.temu.com",
    "www.www.temu.com": "www.temu.com",
    "es.temu.com": "es.temu.com",
    "eu.temu.com": "eu.temu.com",
    "partner.temu.com": "partner.temu.com",
    "seller.temu.com": "seller.temu.com",
    "share.temu.com": "share.temu.com",
    "temu.com.evil.example": "temu.com.evil.example",
    "notemu.com": "notemu.com",
    "temu.es": "temu.es",
    "temu.co.uk": "temu.co.uk",
    "temu.to": "temu.to",
}


@pytest.mark.parametrize(("host", "parser_store"), list(OUT_OF_SCOPE.items()))
def test_out_of_scope_hosts_keep_previous_behavior(host: str, parser_store: str) -> None:
    base = f"https://{host}/-g-{PID}.html"
    url = f"{base}?sku_id=12345&utm_source=x&refer_page_name=home"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.derive_store_name(url) is None
    # Generic cleaning strips only the known tracking key; host, path, other params stay.
    assert MarketplaceRegistry.clean_url(url) == f"{base}?sku_id=12345&refer_page_name=home"
    assert derive_store_name(url) == parser_store


def test_out_of_scope_double_www_bare_domain_has_no_rule() -> None:
    assert MarketplaceRegistry.get_rule("www.www.temu.com") is None


def test_out_of_scope_host_without_currency_keeps_legacy_default() -> None:
    meta = _extract(_og("12.34"), f"https://m.temu.com/-g-{PID}.html")
    assert meta.price == 12.34
    assert meta.currency == "RUB"
    assert meta.store_name == "m.temu.com"


@pytest.mark.asyncio
async def test_out_of_scope_host_service_processes_page_as_before() -> None:
    url = f"https://m.temu.com/-g-{PID}.html"
    preview = await _preview(url, {url: _ok(_page())})
    assert preview.is_fallback is False
    assert preview.title == "Target product"
    assert preview.price == 12.34


# 3-7. Canonical form ---------------------------------------------------------

LOCALES = ("", "/es", "/uk-en", "/de")
SLUG_PATHS = (f"/-g-{PID}.html", f"/some-product-name-g-{PID}.html", f"/-g-{PID}.html/")
NOISE = (
    "_x_sessn_id=abc",
    "refer_page_name=home",
    "refer_page_id=1",
    "top_gallery_url=x",
    "spec_gallery_id=2",
    "_oak_mp_inf=z",
    "share_img=1",
    "_x_share_id=1",
    "gclid=g",
    "utm_source=z",
    "spm=s",
)
ALL_NOISE = "&".join(NOISE)


def _table() -> list[tuple[str, str]]:
    """(dirty url, expected canonical): the slug form keeps its slug, goods.html stays as is."""
    rows: list[tuple[str, str]] = []
    for hi, host in enumerate(IN_SCOPE_HOSTS):
        for li, locale in enumerate(LOCALES):
            for pi, path in enumerate(SLUG_PATHS):
                base = f"https://{host}{locale}{path}"
                expected = f"https://www.temu.com{path.rstrip('/')}"
                rows.append((f"{base}?{NOISE[(hi + li + pi) % len(NOISE)]}", expected))
                rows.append((f"{base}?{ALL_NOISE}", expected))
                rows.append((f"{base}?{NOISE[pi]}#reviews", expected))
            goods = f"https://{host}{locale}/goods.html?goods_id={PID}"
            rows.append((goods, CANON_GOODS))
            rows.append((f"{goods}&{NOISE[(hi + li) % len(NOISE)]}", CANON_GOODS))
            rows.append((f"{goods}&{ALL_NOISE}#reviews", CANON_GOODS))
    return rows


CLEAN_TABLE = _table()


@pytest.mark.parametrize(("url", "expected"), CLEAN_TABLE)
def test_clean_url_canonicalizes_product_links(url: str, expected: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == expected
    assert MarketplaceRegistry.clean_url(cleaned) == cleaned


def _variant_table() -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for host in IN_SCOPE_HOSTS:
        base = f"https://{host}/{SLUG}-g-{PID}.html"
        empty = f"https://{host}/-g-{PID}.html"
        goods = f"https://{host}/goods.html?goods_id={PID}"
        rows += [
            (f"{base}?sku_id={SKU}&refer_page_name=x", CANON_SLUG_SKU),
            (f"{base}?skuId={SKU}", CANON_SLUG_SKU),
            (f"{base}?SKU_ID={SKU}", CANON_SLUG_SKU),
            (f"{empty}?skuId={SKU}", CANON_SKU),
            (f"{goods}&sku_id={SKU}", CANON_GOODS_SKU),
            (f"{goods}&skuId={SKU}&spm=x", CANON_GOODS_SKU),
            (f"https://{host}/es/{SLUG}-g-{PID}.html?_x_sessn_id=1&sku_id={SKU}", CANON_SLUG_SKU),
            (f"{base}?sku_id=abc", CANON_SLUG),
            (f"{base}?sku_id=", CANON_SLUG),
            (f"{base}?sku_id=abc&sku_id=111&sku_id=222", f"{CANON_SLUG}?sku_id=111"),
            (f"{base}?goods_id={OTHER_PID}", CANON_SLUG),
            (f"{goods}&sku_id=abc", CANON_GOODS),
        ]
    return rows


VARIANT_TABLE = _variant_table()


@pytest.mark.parametrize(("url", "expected"), VARIANT_TABLE)
def test_clean_url_keeps_numeric_variant_only(url: str, expected: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == expected
    assert MarketplaceRegistry.clean_url(cleaned) == cleaned


def test_regional_collapse_yields_exactly_one_string_per_form() -> None:
    # Host, locale, noise and trailing slash collapse; the slug text and the path form do not.
    plain = {MarketplaceRegistry.clean_url(u) for u, _ in CLEAN_TABLE}
    assert plain == {CANON, CANON_SLUG, CANON_GOODS}
    for target in (CANON_SLUG_SKU, CANON_GOODS_SKU, CANON_SKU):
        variants = {
            MarketplaceRegistry.clean_url(u) for u, expected in VARIANT_TABLE if expected == target
        }
        assert variants == {target}


def test_canonical_links_are_fixed_points() -> None:
    for canon in (CANON, CANON_SKU, CANON_SLUG, CANON_SLUG_SKU, CANON_GOODS, CANON_GOODS_SKU):
        assert MarketplaceRegistry.clean_url(canon) == canon


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"http://temu.com/-g-{PID}.html", CANON),
        (f"HTTPS://WWW.TEMU.COM/-g-{PID}.html", CANON),
        (f"https://temu.com/-g-{PID}.html?x=1#f", CANON),
        (f"http://temu.com/{SLUG}-g-{PID}.html", CANON_SLUG),
        (f"HTTPS://WWW.TEMU.COM/{SLUG}-g-{PID}.html#f", CANON_SLUG),
        (f"https://www.temu.com/a-g-b-g-{PID}.html", f"https://www.temu.com/a-g-b-g-{PID}.html"),
    ],
)
def test_clean_url_normalizes_scheme_host_fragment(url: str, expected: str) -> None:
    assert MarketplaceRegistry.clean_url(url) == expected


@pytest.mark.parametrize("pid", ["0601099512345678", "12345678", "12345678901234567890"])
def test_product_id_is_copied_verbatim(pid: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(f"https://temu.com/es/x-g-{pid}.html?spm=x")
    assert cleaned == f"https://www.temu.com/x-g-{pid}.html"
    goods = MarketplaceRegistry.clean_url(f"https://temu.com/es/goods.html?goods_id={pid}&spm=x")
    assert goods == f"https://www.temu.com/goods.html?goods_id={pid}"


# 8. Non-product links on in-scope hosts --------------------------------------

NON_PRODUCT_PATHS = (
    "/",
    "/es/",
    "/search_result.html?search_key=x",
    f"/-o3-{PID}.html",
    "/channel/best-sellers.html",
    "/goods.html",
    "/goods.html?goods_id=abc",
    "/goods.html?goods_id=123",
    f"/some-g-{PID}.txt",
    f"/seller-m-{PID}.html",
)


def _non_product_urls() -> list[tuple[str, str]]:
    """(input url with spm/utm noise, literal generic-clean result measured on unmodified code)."""
    rows = []
    for i, path in enumerate(NON_PRODUCT_PATHS):
        host = IN_SCOPE_HOSTS[i % len(IN_SCOPE_HOSTS)]
        sep = "&" if "?" in path else "?"
        rows.append(
            (f"https://{host}{path}{sep}spm=x&utm_source=y", f"https://{host}{path}{sep}spm=x")
        )
    return rows


NON_PRODUCT_URLS = _non_product_urls()


@pytest.mark.parametrize(("url", "generic"), NON_PRODUCT_URLS)
def test_non_product_links_use_generic_cleaning(url: str, generic: str) -> None:
    # Pinned on unmodified code: generic cleaning removes only utm_source; spm stays.
    cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == generic
    assert cleaned != CANON


@pytest.mark.parametrize(("url", "generic"), NON_PRODUCT_URLS)
def test_non_product_links_have_rule_but_no_product_identity(url: str, generic: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, BaseMarketplaceRule)
    assert rule.product_identity(url) is None
    assert MarketplaceRegistry.derive_store_name(url) == "Temu"


# 9. Credentials / bad port / logging -----------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"https://user:secretpw@www.temu.com/-g-{PID}.html?spm=secretval",
        f"https://www.temu.com:bad/-g-{PID}.html?spm=secretval",
    ],
)
def test_credentials_and_bad_port_do_not_raise_or_leak(
    url: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == url  # generic cleaning result, pinned on unmodified code
    assert "secretpw" not in caplog.text
    assert "secretval" not in caplog.text
    assert PID not in caplog.text


def test_clean_logs_removed_param_names_not_values(caplog: pytest.LogCaptureFixture) -> None:
    url = f"https://temu.com/es/x-g-{PID}.html?spm=secretval&_x_sessn_id=sessval&sku_id={SKU}"
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(url)
    records = [r for r in caplog.records if getattr(r, "event", None) == "marketplace_url_cleaned"]
    assert len(records) == 1
    removed = set(records[0].removed_keys)  # type: ignore[attr-defined]
    assert {"spm", "_x_sessn_id"} <= removed
    assert "sku_id" not in removed
    assert "secretval" not in caplog.text
    assert "sessval" not in caplog.text
    assert PID not in caplog.text


# 10-14. Price and currency (extractor level, base_url=CANON) -----------------


@pytest.mark.parametrize(
    ("html", "price", "currency"),
    [
        (_ld({"price": "12.34", "priceCurrency": "USD"}), 12.34, "USD"),
        (_og("12.34", "USD"), 12.34, "USD"),
        (_og("1 234,56 руб."), 1234.56, "RUB"),
        (_og("12,34 €"), 12.34, "EUR"),
        (_og("US $12.34"), 12.34, "USD"),
        (_og("€ 9,99"), 9.99, "EUR"),
    ],
    ids=["ld_usd", "og_usd", "rub_word", "eur_suffix", "us_dollar", "eur_prefix"],
)
def test_explicit_currency_prices(html: str, price: float, currency: str) -> None:
    meta = _extract(html)
    assert meta.price == price
    assert meta.currency == currency


AMBIGUOUS = [
    pytest.param(_og("12.34"), id="no_currency"),
    pytest.param(_og("$12.34"), id="dollar_prefix"),
    pytest.param(_og("12,34 $"), id="dollar_suffix"),
    pytest.param(_og("¥ 100"), id="yen"),
    pytest.param(_ld({"price": "12.34", "priceCurrency": "???"}), id="unknown_code"),
]


@pytest.mark.parametrize("html", AMBIGUOUS)
def test_ambiguous_currency_empties_both_fields(html: str) -> None:
    meta = _extract(html)
    assert meta.price is None
    assert meta.currency is None


@pytest.mark.parametrize(
    ("html", "price", "currency"),
    [
        (_og("12.34"), 12.34, "RUB"),
        (_og("$12.34"), 12.34, "USD"),
        (_og("12,34 $"), 12.34, "USD"),
        (_og("¥ 100"), 100, "CNY"),
        (_ld({"price": "12.34", "priceCurrency": "???"}), 12.34, "RUB"),
    ],
    ids=["no_currency", "dollar_prefix", "dollar_suffix", "yen", "unknown"],
)
def test_other_stores_keep_currency_guessing(html: str, price: float, currency: str) -> None:
    # Guard (measured on unmodified code): non-Temu behavior must not change.
    meta = _extract(html, "https://www.ozon.ru/product/x-1/")
    assert meta.price == price
    assert meta.currency == currency


@pytest.mark.asyncio
async def test_service_drops_price_without_unambiguous_currency() -> None:
    preview = await _preview(CANON, {CANON: _ok(_og("12.34"))})
    assert preview.is_fallback is False
    assert preview.title == "Test product"
    assert preview.price is None
    assert preview.currency is None


# 13. Several prices ------------------------------------------------------------

_USD = "USD"
MULTI_PRICE = [
    pytest.param(
        {"@type": "AggregateOffer", "lowPrice": "5", "highPrice": "9", "priceCurrency": _USD},
        id="aggregate_range",
    ),
    pytest.param(
        [{"price": "5", "priceCurrency": _USD}, {"price": "9", "priceCurrency": _USD}],
        id="offers_list_differ",
    ),
]


@pytest.mark.parametrize("offers", MULTI_PRICE)
def test_multiple_prices_empty_both_fields(offers: Any) -> None:
    meta = _extract(_ld(offers))
    assert meta.price is None
    assert meta.currency is None


def _spec(price_type: str | None, price: str) -> dict[str, str]:
    spec = {"@type": "UnitPriceSpecification", "price": price, "priceCurrency": _USD}
    if price_type is not None:
        spec["priceType"] = f"https://schema.org/{price_type}"
    return spec


@pytest.mark.parametrize(
    ("offers", "price"),
    [
        pytest.param(
            [{"price": "5", "priceCurrency": _USD}, {"price": "5", "priceCurrency": _USD}],
            5,
            id="offers_list_same",
        ),
        pytest.param(
            {"@type": "AggregateOffer", "lowPrice": "5", "highPrice": "5", "priceCurrency": _USD},
            5,
            id="aggregate_equal",
        ),
        pytest.param(
            {"@type": "Offer", "priceSpecification": [_spec("ListPrice", "20"), _spec(None, "12")]},
            12,
            id="list_price_ignored",
        ),
        pytest.param(
            {
                "@type": "Offer",
                "priceSpecification": [_spec("StrikethroughPrice", "20"), _spec(None, "12")],
            },
            12,
            id="strikethrough_ignored",
        ),
    ],
)
def test_non_ambiguous_offers_keep_actual_price(offers: Any, price: float) -> None:
    meta = _extract(_ld(offers))
    assert meta.price == price
    assert meta.currency == "USD"


def test_ambiguous_json_ld_blocks_opengraph_price() -> None:
    data = {
        "@type": "Product",
        "name": "X",
        "offers": {"@type": "AggregateOffer", "lowPrice": "5", "highPrice": "9"},
    }
    html = (
        '<html><head><meta property="product:price:amount" content="9.99">'
        '<meta property="product:price:currency" content="USD">'
        f'<script type="application/ld+json">{json.dumps(data)}</script></head></html>'
    )
    meta = _extract(html)
    assert meta.price is None
    assert meta.currency is None


def test_currency_without_price_is_empty_but_text_fields_kept() -> None:
    html = (
        '<html><head><meta property="og:title" content="Only title">'
        '<meta property="og:image" content="https://img.kwcdn.com/product/open/a.jpg">'
        '<script type="application/ld+json">{"@type":"Product","name":"Only title",'
        '"offers":{"priceCurrency":"USD"}}</script></head></html>'
    )
    meta = _extract(html)
    assert meta.price is None
    assert meta.currency is None
    assert meta.title == "Only title"
    assert meta.image_url == "https://img.kwcdn.com/product/open/a.jpg"


# 15. Store name ----------------------------------------------------------------

_SITE_NAMES = [
    f'<html><head><meta property="og:site_name" content="{name}"></head></html>'
    for name in ("Temu", "Temu.com", "Some Other Shop")
]
_BRAND = (
    '<html><head><script type="application/ld+json">{"@type":"Product","name":"X",'
    '"brand":{"@type":"Brand","name":"Xiaomi"}}</script></head></html>'
)


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
@pytest.mark.parametrize("html", [*_SITE_NAMES, _BRAND], ids=["temu", "temu_com", "other", "brand"])
def test_rule_store_name_beats_page_names(host: str, html: str) -> None:
    assert _extract(html, f"https://{host}/-g-{PID}.html").store_name == "Temu"


def test_other_store_og_site_name_still_wins() -> None:
    html = '<html><head><meta property="og:site_name" content="Ozon Shop"></head></html>'
    assert _extract(html, "https://www.ozon.ru/product/x-1/").store_name == "Ozon Shop"


def test_out_of_scope_host_og_site_name_still_wins() -> None:
    html = '<html><head><meta property="og:site_name" content="Temu Mobile"></head></html>'
    meta = _extract(html, f"https://m.temu.com/-g-{PID}.html")
    assert meta.store_name == "Temu Mobile"


# 16-18. Service wiring ---------------------------------------------------------


@pytest.mark.asyncio
async def test_service_requests_and_returns_canonical_url() -> None:
    dirty = f"https://www.temu.com/es/{SLUG}-g-{PID}.html?sku_id={SKU}&_x_sessn_id=1"
    # The route holds only the canonical link: any other request is an unknown route.
    preview = await _preview(dirty, {CANON_SLUG_SKU: _ok(_page())})
    assert preview.is_fallback is False
    assert preview.url == CANON_SLUG_SKU
    assert preview.store_name == "Temu"


SHARE_QUERY = "_x_share_id=1&share_img=1&refer_page_name=x&refer_page_id=2&refer_page_sn=3"


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
def test_long_share_links_collapse_to_canonical(host: str) -> None:
    url = f"https://{host}/es/{SLUG}-g-{PID}.html?{SHARE_QUERY}&_x_ads_channel=1"
    assert MarketplaceRegistry.clean_url(url) == CANON_SLUG


def test_short_share_domain_keeps_previous_behavior() -> None:
    url = "https://share.temu.com/abc123"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == url
    assert derive_store_name(url) == "share.temu.com"


@pytest.mark.asyncio
async def test_short_share_domain_service_path_is_generic() -> None:
    url = "https://share.temu.com/abc123"
    preview = await _preview(url, {url: _ok(_page())})
    assert preview.is_fallback is False
    assert preview.store_name == "share.temu.com"
    assert preview.title == "Target product"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("raw", "cleaned"),
    [
        (
            "Красные туфли https://www.temu.com/search_result.html?search_key=x",
            "https://www.temu.com/search_result.html?search_key=x",
        ),
        ("https://temu.com/", "https://temu.com/"),
    ],
)
async def test_non_product_link_degrades_without_network(raw: str, cleaned: str) -> None:
    preview = await _preview(raw, {})  # empty route: any request is an unknown route
    assert preview.is_fallback is True
    assert preview.fallback_reason == "not_a_product_link"
    assert preview.store_name == "Temu"
    assert preview.url == cleaned
    assert preview.title == ("Красные туфли" if raw.startswith("Красные") else None)
    assert preview.price is None
    assert preview.image_url is None


# 19. Redirects -----------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"https://www.temu.com/es/some-slug-g-{PID}.html?refer_page_name=x",
        f"https://temu.com/goods.html?goods_id={PID}",
    ],
)
async def test_redirect_between_allowed_forms_same_product_is_followed(target: str) -> None:
    dirty = f"https://temu.com/es/{SLUG}-g-{PID}.html?_x_sessn_id=1"
    responses = {CANON_SLUG: _redirect(target), target: _ok(_page())}
    preview = await _preview(dirty, responses)
    assert preview.is_fallback is False
    assert preview.url == CANON_SLUG
    assert preview.title == "Target product"
    assert preview.price == 12.34
    assert preview.currency == "USD"
    assert preview.store_name == "Temu"


OFF_PRODUCT_TARGETS = [
    pytest.param("https://www.temu.com/", id="home"),
    pytest.param("https://www.temu.com/login.html", id="login"),
    pytest.param(f"https://m.temu.com/-g-{PID}.html", id="mobile_host_same_pid"),
    pytest.param(f"https://www.temu.com/-g-{OTHER_PID}.html", id="other_product"),
    pytest.param("https://www.temu.com/goods.html", id="goods_without_id"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("target", OFF_PRODUCT_TARGETS)
async def test_redirect_off_product_degrades(target: str) -> None:
    responses = {CANON: _redirect(target), target: _ok(_page("Foreign page"))}
    preview = await _preview(CANON, responses)
    assert preview.is_fallback is True
    assert preview.fallback_reason == "redirected_off_product"
    assert preview.url == CANON
    assert preview.store_name == "Temu"
    assert preview.title is None
    assert preview.price is None
    assert preview.image_url is None


def _cached_service(urls: tuple[str, ...]) -> ItemPreviewService:
    config = _config({})  # empty route: a network request would be an unknown route
    cache = PreviewCache()
    metadata = ExtractedMetadata(title="Cached product", price=9.99, currency="USD")
    cache.entries[f"{config.cache_identity}:{CANON}"] = CacheEntry(metadata, urls, 10**12)
    return ItemPreviewService(routes=config, cache=cache)


@pytest.mark.asyncio
async def test_cache_hit_with_off_product_destination_degrades() -> None:
    service = _cached_service((CANON, f"https://m.temu.com/-g-{PID}.html"))
    preview = await service.fetch_preview(CANON)
    assert preview.is_fallback is True
    assert preview.fallback_reason == "redirected_off_product"
    assert preview.url == CANON
    assert preview.store_name == "Temu"
    assert preview.title is None
    assert preview.price is None


@pytest.mark.asyncio
async def test_cache_hit_with_same_product_destination_is_used() -> None:
    service = _cached_service((CANON, f"https://temu.com/goods.html?goods_id={PID}"))
    preview = await service.fetch_preview(CANON)
    assert preview.is_fallback is False
    assert preview.title == "Cached product"
    assert preview.price == 9.99
    assert preview.store_name == "Temu"


# 20. SSRF on redirect (guard, green before and after) --------------------------


@pytest.mark.asyncio
async def test_dns_stub_does_not_allow_loopback() -> None:
    patched = vars(fetcher_module)["resolve_and_validate_host"]  # the autouse stub
    with pytest.raises(SSRFBlockedError):
        await patched("127.0.0.1", 80)
    with pytest.raises(SSRFBlockedError):
        await patched("169.254.169.254", 80)
    assert await patched("www.temu.com", 443) == ["8.8.8.8"]


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["http://127.0.0.1/", "http://169.254.169.254/latest"])
async def test_redirect_to_internal_address_is_ssrf_blocked(target: str) -> None:
    # No route for the target on purpose: reaching it would mean the block failed.
    preview = await _preview(CANON, {CANON: _redirect(target)})
    assert preview.is_fallback is True
    assert preview.fallback_reason == "ssrf_blocked"


# 21. Anti-bot ------------------------------------------------------------------


def _assert_degraded(preview: Any, url: str = CANON) -> None:
    assert preview.is_fallback is True
    assert preview.fallback_reason == "anti_bot_challenge"
    assert preview.store_name == "Temu"
    assert preview.url == url
    assert preview.title is None


@pytest.mark.asyncio
async def test_antibot_cassette_degrades_with_store_and_canonical_url() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "temu_antibot.yaml")
    assert cassette.interactions[0].response.status_code == 403
    dirty = f"https://temu.com/es/slug-g-{PID}.html?_x_sessn_id=1&utm_source=share"
    preview = await ItemPreviewService().fetch_preview(
        dirty, routes=cassette_replay_routes(cassette)
    )
    _assert_degraded(preview, f"https://www.temu.com/slug-g-{PID}.html")


@pytest.mark.asyncio
@pytest.mark.parametrize("token", ["access denied", "turnstile"])
async def test_antibot_200_ok_with_generic_signature_degrades(token: str) -> None:
    assert token in CHALLENGE_SIGNATURES
    body = (
        "<html><head><title>Security Check</title></head><body>"
        f"<div>{token}: please verify</div></body></html>"
    )
    preview = await _preview(CANON, {CANON: _ok(body)})
    _assert_degraded(preview)


@pytest.mark.asyncio
async def test_antibot_503_degrades() -> None:
    body = b"<html><body>Service Unavailable</body></html>"
    preview = await _preview(CANON, {CANON: (503, HTML_HEADERS, body)})
    assert preview.is_fallback is True
    assert preview.store_name == "Temu"
    assert preview.url == CANON


def test_product_cassette_body_contains_no_challenge_signature() -> None:
    body = Cassette.load(CASSETTES_DIR / "temu_product.yaml").interactions[0].response.body
    lowered = body.lower()
    assert [sig for sig in CHALLENGE_SIGNATURES if sig in lowered] == []


# Literal list measured on unmodified code: WISHENKA-412 adds no Temu signatures.
EXPECTED_CHALLENGE_SIGNATURES = [
    "_cf_chl_opt",
    "challenge-running",
    "just a moment...",
    "cf-mitigated",
    "turnstile",
    "checking your browser",
    "access denied",
    "waf",
    "ddos-guard",
    "qrator",
    "qrator_jsid",
    "qrator-js",
    "доступ ограничен",
    "доступ временно ограничен",
    "почти готово",
    "проверка браузера",
    "подтвердите, что запросы отправляли вы, а не робот",
    "smartcaptcha",
    "showcaptcha",
    "firewall-container",
    "antibot-challenge",
    "ozon-captcha",
    "fab_chlg",
    "validatecaptcha",
    "api-services-support@amazon",
    "enter the characters you see below",
    "introduce los caracteres",
    "_____tmd_____",
    "x5secdata",
    "baxia-dialog",
]


def test_challenge_signatures_have_no_new_temu_entries() -> None:
    assert list(CHALLENGE_SIGNATURES) == EXPECTED_CHALLENGE_SIGNATURES


# 22. Incomplete / empty responses ---------------------------------------------


@pytest.mark.asyncio
async def test_page_with_title_but_no_price_is_not_a_fallback() -> None:
    preview = await _preview(CANON, {CANON: _ok(_og(None))})
    assert preview.is_fallback is False
    assert preview.title == "Test product"
    assert preview.price is None
    assert preview.currency is None


@pytest.mark.asyncio
async def test_empty_html_degrades_to_empty_fields_with_store() -> None:
    preview = await _preview(CANON, {CANON: _ok("<html></html>")})
    assert preview.price is None
    assert preview.currency is None
    assert preview.image_url is None
    assert preview.store_name == "Temu"


# 23. Product cassette ----------------------------------------------------------


@pytest.mark.asyncio
async def test_product_cassette_extracts_fields() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "temu_product.yaml")
    dirty = f"https://temu.com/es/x-g-{PID}.html?sku_id={SKU}&_x_sessn_id=1"
    preview = await ItemPreviewService().fetch_preview(
        dirty, routes=cassette_replay_routes(cassette)
    )
    assert preview.is_fallback is False
    assert preview.fallback_reason is None
    assert preview.url == f"https://www.temu.com/x-g-{PID}.html?sku_id={SKU}"
    assert preview.title == "Wireless Bluetooth Earbuds Sport 5.3"
    assert preview.price == 14.99
    assert preview.currency == "USD"
    assert preview.image_url == "https://img.kwcdn.com/product/open/earbuds-sport-53.jpg"
    assert preview.store_name == "Temu"


# 24. Compatibility with other stores (guard, measured on unmodified code) ------

OTHER_STORES = [
    (
        "https://www.ozon.ru/product/x-123/?utm_source=a",
        "OzonRule",
        "Ozon",
        "https://www.ozon.ru/product/x-123/",
    ),
    (
        "https://www.wildberries.ru/catalog/123/detail.aspx?targetUrl=x",
        "WildberriesRule",
        "Wildberries",
        "https://www.wildberries.ru/catalog/123/detail.aspx",
    ),
    (
        "https://market.yandex.ru/product--x/123?cpc=1",
        "YandexMarketRule",
        "Яндекс Маркет",
        "https://market.yandex.ru/product--x/123?cpc=1",
    ),
    (
        "https://www.avito.ru/moskva/x_123?context=a",
        "AvitoRule",
        "Авито",
        "https://www.avito.ru/moskva/x_123?context=a",
    ),
    (
        "https://megamarket.ru/catalog/details/x-1/?utm_source=a",
        "MegamarketRule",
        "Мегамаркет",
        "https://megamarket.ru/catalog/details/x-1/",
    ),
    (
        "https://www.amazon.es/dp/B0ABCD1234?tag=x",
        "AmazonEsRule",
        "Amazon",
        "https://www.amazon.es/dp/B0ABCD1234",
    ),
    (
        "https://www.amazon.com/dp/B0ABCD1234?tag=x",
        "NoneType",
        None,
        "https://www.amazon.com/dp/B0ABCD1234?tag=x",
    ),
    (
        "https://www.aliexpress.com/item/1005005123456789.html?spm=x",
        "AliExpressRule",
        "AliExpress",
        "https://www.aliexpress.com/item/1005005123456789.html",
    ),
    (
        "https://unknown.example.com/p?a=1&utm_source=z",
        "NoneType",
        None,
        "https://unknown.example.com/p?a=1",
    ),
]


@pytest.mark.parametrize(("url", "rule_name", "store", "cleaned"), OTHER_STORES)
def test_other_stores_registry_table_unchanged(
    url: str, rule_name: str, store: str | None, cleaned: str
) -> None:
    assert type(MarketplaceRegistry.get_rule(url)).__name__ == rule_name
    assert MarketplaceRegistry.derive_store_name(url) == store
    assert MarketplaceRegistry.clean_url(url) == cleaned


def _builtin_rule_names() -> list[str]:
    return [type(rule).__name__ for rule in vars(marketplaces_module)["_BUILTIN_RULES"]]


def test_builtin_rules_keep_previous_order() -> None:
    assert _builtin_rule_names()[:2] == ["AmazonEsRule", "AliExpressRule"]


def test_builtin_rules_end_with_temu_rule() -> None:
    assert _builtin_rule_names() == [
        "AmazonEsRule",
        "AliExpressRule",
        "TemuRule",
        "MiraviaRule",
        "ElCorteInglesRule",
        "PcComponentesRule",
        "MediaMarktRule",
        "DecathlonRule",
        "IkeaRule",
        "ZaraRule",
        "ZalandoRule",
        "LegoRule",
        "AppleRule",
        "CarrefourRule",
    ]


def test_external_rules_file_does_not_remove_temu_rule(tmp_path: Path) -> None:
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(
        'version: 1\nmarketplaces:\n  - name: "KazanExpress"\n    domains:\n'
        '      - "kazanexpress.ru"\n',
        encoding="utf-8",
    )
    assert MarketplaceRegistry.configure(rules_file) is True
    url = f"https://temu.com/es/x-g-{PID}.html?spm=x"
    assert MarketplaceRegistry.derive_store_name(url) == "Temu"
    assert MarketplaceRegistry.clean_url(url) == f"https://www.temu.com/x-g-{PID}.html"


# 25-26. Currency defaults and degraded DTOs ------------------------------------


def test_currency_defaults_unchanged() -> None:
    assert ExtractedMetadata().currency == DEFAULT_CURRENCY
    assert ItemPreviewDTO().currency == DEFAULT_CURRENCY
    assert DEFAULT_CURRENCY == "RUB"


@pytest.mark.asyncio
async def test_degraded_antibot_dto_has_no_price_and_default_currency() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "temu_antibot.yaml")
    preview = await ItemPreviewService().fetch_preview(
        f"https://www.temu.com/slug-g-{PID}.html", routes=cassette_replay_routes(cassette)
    )
    assert preview.is_fallback is True
    assert preview.fallback_reason == "anti_bot_challenge"
    assert preview.store_name == "Temu"
    assert preview.price is None
    assert preview.currency == "RUB"


@pytest.mark.asyncio
async def test_degraded_non_product_dto_has_no_price_and_default_currency() -> None:
    preview = await _preview("https://temu.com/", {})
    assert preview.fallback_reason == "not_a_product_link"
    assert preview.price is None
    assert preview.currency == "RUB"


@pytest.mark.asyncio
async def test_degraded_redirect_dto_has_no_price_and_default_currency() -> None:
    target = "https://www.temu.com/"
    preview = await _preview(CANON, {CANON: _redirect(target), target: _ok(_page())})
    assert preview.fallback_reason == "redirected_off_product"
    assert preview.price is None
    assert preview.currency == "RUB"


# 27. ASCII-digit and trailing-newline strictness (review fix) ------------------

_ARABIC_ID = "".join(chr(0x0661 + i) for i in range(9))
_FULLWIDTH_ID = "".join(chr(0xFF11 + i) for i in range(9))
_STRICT_BAD_URLS = [
    f"https://www.temu.com/goods.html?goods_id={PID}%0A",
    f"https://www.temu.com/goods.html?goods_id={_ARABIC_ID}",
    f"https://www.temu.com/goods.html?goods_id={_FULLWIDTH_ID}",
    f"https://www.temu.com/-g-{_ARABIC_ID}.html",
    f"https://www.temu.com/-g-{_FULLWIDTH_ID}.html",
]
_STRICT_BAD_SKU_URLS = [
    f"{CANON}?sku_id=123%0A",
    f"{CANON}?sku_id={_ARABIC_ID}",
    f"{CANON}?sku_id={_FULLWIDTH_ID}",
]


@pytest.mark.parametrize("url", _STRICT_BAD_URLS)
def test_strict_ascii_ids_are_not_product_links(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, BaseMarketplaceRule)
    assert rule.product_identity(url) is None
    cleaned = rule.clean_url(url)
    assert cleaned == BaseMarketplaceRule.clean_url(rule, url)
    assert "\n" not in cleaned
    assert "-g-" not in cleaned or cleaned == url  # never rewritten to a canonical URL
    assert rule.clean_url(cleaned) == cleaned


@pytest.mark.parametrize("url", _STRICT_BAD_SKU_URLS)
def test_strict_ascii_sku_is_dropped_from_canonical_url(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, BaseMarketplaceRule)
    assert rule.product_identity(url) == PID
    cleaned = rule.clean_url(url)
    assert cleaned == CANON
    assert "\n" not in cleaned and cleaned.isascii()
    assert rule.clean_url(cleaned) == cleaned


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.temu.com/goods.html?goods_id={PID}",
        f"https://www.temu.com/goods.html?goods_id={PID}&sku_id={SKU}",
        f"https://www.temu.com/some-name-g-{PID}.html?sku_id={SKU}&utm_source=x",
        CANON,
        CANON_SKU,
    ],
)
def test_strict_valid_links_unaffected_and_idempotent(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, BaseMarketplaceRule)
    assert rule.product_identity(url) == PID
    cleaned = rule.clean_url(url)
    assert cleaned.isascii() and "\n" not in cleaned
    assert rule.clean_url(cleaned) == cleaned
    assert rule.product_identity(cleaned) == rule.product_identity(url)


# 28. Observability (caplog; assertions scoped to the specific records) ---------------


def _events(caplog: pytest.LogCaptureFixture, event: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if getattr(r, "event", None) == event]


def _record_text(record: logging.LogRecord) -> str:
    """Message plus every extra value of a record (scoped, ignores other events)."""
    base = vars(logging.makeLogRecord({}))
    extras = {k: v for k, v in vars(record).items() if k not in base}
    return record.getMessage() + " " + repr(extras)


def _extra(record: logging.LogRecord, key: str) -> Any:
    return getattr(record, key)


_OBS_SKU = "98765432109876"
_OBS_GOODS_LINKS = [
    f"https://{{host}}/es/some-slug-g-{PID}.html?sku_id={_OBS_SKU}&spm=secret-spm-val"
    "&_x_sessn_id=secret-sess-val&refer_page_name=secret-refer-val",
    f"https://{{host}}/goods.html?goods_id={PID}&skuId={_OBS_SKU}&spm=secret-spm-val"
    "&_x_sessn_id=secret-sess-val&refer_page_name=secret-refer-val",
]
_OBS_SECRET_VALUES = (
    "secret-spm-val",
    "secret-sess-val",
    "secret-refer-val",
    _OBS_SKU,
    PID,
)


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
@pytest.mark.parametrize("template", _OBS_GOODS_LINKS)
def test_obs_url_cleaned_logs_param_names_not_values(
    host: str, template: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(template.format(host=host))
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    assert _extra(records[0], "url_domain") == "temu"
    assert _extra(records[0], "removed_params_count") == 3
    assert _extra(records[0], "removed_keys") == ["spm", "_x_sessn_id", "refer_page_name"]
    text = _record_text(records[0])
    for secret in _OBS_SECRET_VALUES:
        assert secret not in text
    assert host not in text


def test_obs_url_cleaned_not_logged_when_nothing_removed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(CANON_SKU)
        MarketplaceRegistry.clean_url(f"https://www.temu.com/goods.html?goods_id={PID}")
    assert not _events(caplog, "marketplace_url_cleaned")


@pytest.mark.asyncio
@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
async def test_obs_non_product_link_event(host: str, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        await _preview(f"https://{host}/search_result.html?search_key=secret-q-val", {})
    records = _events(caplog, "item_preview_non_product_link")
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    assert _extra(records[0], "fallback_reason") == "not_a_product_link"
    assert _extra(records[0], "url_domain") == "temu.com"
    assert "input_type" in vars(records[0])
    text = _record_text(records[0])
    assert "secret-q-val" not in text
    assert "search_key" not in text
    assert "search_result" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
async def test_obs_redirect_off_product_event(host: str, caplog: pytest.LogCaptureFixture) -> None:
    source = f"https://{host}/-g-{PID}.html"
    target = f"https://m.temu.com/-g-{OTHER_PID}.html?k=secret-r-val"
    responses = {f"https://www.temu.com/-g-{PID}.html": _redirect(target), target: _ok(_page())}
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        await _preview(source, responses)
    records = _events(caplog, "item_preview_redirect_rejected")
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    assert _extra(records[0], "fallback_reason") == "redirected_off_product"
    assert _extra(records[0], "url_domain") == "temu.com"
    assert _extra(records[0], "response_domain") == "m.temu.com"
    text = _record_text(records[0])
    assert "secret-r-val" not in text
    assert OTHER_PID not in text
    assert PID not in text


def test_obs_ambiguous_price_logs_reason_without_values(
    caplog: pytest.LogCaptureFixture,
) -> None:
    offers = {
        "@type": "AggregateOffer",
        "lowPrice": "5.55",
        "highPrice": "9.99",
        "priceCurrency": _USD,
    }
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        meta = _extract(_ld(offers))
    assert meta.price is None
    records = _events(caplog, "strict_price_dropped")
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG
    assert _extra(records[0], "reason") == "ambiguous_price"
    assert _extra(records[0], "url_domain") == "temu.com"
    text = _record_text(records[0])
    assert "5.55" not in text
    assert "9.99" not in text


@pytest.mark.parametrize("raw", ["12.34", "$77.77"])
def test_obs_ambiguous_currency_logs_reason_without_values(
    raw: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        meta = _extract(_og(raw))
    assert meta.price is None
    records = _events(caplog, "strict_price_dropped")
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG
    assert _extra(records[0], "reason") == "ambiguous_currency"
    assert _extra(records[0], "url_domain") == "temu.com"
    text = _record_text(records[0])
    assert "12.34" not in text
    assert "77.77" not in text


def test_obs_list_price_ignored_logs_reason_without_values(
    caplog: pytest.LogCaptureFixture,
) -> None:
    offers = {
        "@type": "Offer",
        "priceSpecification": [
            {
                "@type": "UnitPriceSpecification",
                "priceType": "https://schema.org/ListPrice",
                "price": "20.20",
                "priceCurrency": _USD,
            },
            {"@type": "UnitPriceSpecification", "price": "12.12", "priceCurrency": _USD},
        ],
    }
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        meta = _extract(_ld(offers))
    assert meta.price == 12.12
    assert not _events(caplog, "strict_price_dropped")
    records = _events(caplog, "strict_list_price_ignored")
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG
    assert _extra(records[0], "reason") == "list_price_ignored"
    assert _extra(records[0], "url_domain") == "temu.com"
    text = _record_text(records[0])
    assert "20.20" not in text
    assert "12.12" not in text


def test_obs_clean_extraction_and_other_stores_emit_no_strict_events(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        meta = _extract(_og("12.34", "USD"))
        _extract(_og("12.34"), "https://www.ozon.ru/product/x-1/")
        _extract(_og("5,00 €"), "https://www.ozon.ru/product/x-1/")
    assert meta.price == 12.34
    assert meta.currency == "USD"
    assert not [r for r in caplog.records if str(getattr(r, "event", "")).startswith("strict_")]


# 29. Kept slug / kept goods.html form / safe-slug policy (blocker fix TD-1) ----------------
#
# The cleaned URL is fetched AND stored as the wish link, so it must never be an unverified
# rewrite: the user's own path form and slug stay, only tracking is stripped.


def _rule() -> BaseMarketplaceRule:
    rule = MarketplaceRegistry.get_rule(f"https://www.temu.com/{SLUG}-g-{PID}.html")
    assert isinstance(rule, BaseMarketplaceRule)
    return rule


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
@pytest.mark.parametrize("locale", LOCALES)
def test_slug_is_kept_and_locale_is_dropped(host: str, locale: str) -> None:
    url = f"https://{host}{locale}/{SLUG}-g-{PID}.html?spm=x&sku_id={SKU}#frag"
    assert MarketplaceRegistry.clean_url(url) == CANON_SLUG_SKU


@pytest.mark.parametrize("locale", ["es", "uk-en", "pt-br", "de"])
def test_locale_and_no_locale_variants_collapse_to_one_form(locale: str) -> None:
    with_locale = MarketplaceRegistry.clean_url(f"https://www.temu.com/{locale}/foo-g-{PID}.html")
    without = MarketplaceRegistry.clean_url(f"https://temu.com/foo-g-{PID}.html/")
    assert with_locale == without == f"https://www.temu.com/foo-g-{PID}.html"


def test_different_slugs_for_same_id_stay_distinct() -> None:
    # A slug is cosmetic page text, not region/language: accepted narrowing of "one form".
    first = MarketplaceRegistry.clean_url(f"https://temu.com/aaa-g-{PID}.html?spm=1")
    second = MarketplaceRegistry.clean_url(f"https://temu.com/bbb-g-{PID}.html?spm=1")
    assert first == f"https://www.temu.com/aaa-g-{PID}.html"
    assert second == f"https://www.temu.com/bbb-g-{PID}.html"
    assert first != second
    rule = _rule()
    assert rule.product_identity(first) == rule.product_identity(second) == PID


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
def test_empty_slug_is_valid_and_canonicalizes_to_itself(host: str) -> None:
    assert MarketplaceRegistry.clean_url(f"https://{host}/-g-{PID}.html") == CANON
    assert MarketplaceRegistry.clean_url(f"https://{host}/es/-g-{PID}.html?spm=x") == CANON
    assert MarketplaceRegistry.clean_url(CANON) == CANON


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
@pytest.mark.parametrize("locale", LOCALES)
def test_goods_html_form_is_kept_not_folded_into_a_path(host: str, locale: str) -> None:
    base = f"https://{host}{locale}/goods.html"
    assert MarketplaceRegistry.clean_url(f"{base}?goods_id={PID}") == CANON_GOODS
    assert MarketplaceRegistry.clean_url(f"{base}?spm=x&goods_id={PID}&utm_source=y") == CANON_GOODS
    with_sku = f"{base}?sku_id={SKU}&goods_id={PID}&refer_page_name=x"
    assert MarketplaceRegistry.clean_url(with_sku) == CANON_GOODS_SKU
    assert MarketplaceRegistry.clean_url(f"{base}?GOODS_ID={PID}&skuId={SKU}") == CANON_GOODS_SKU


def test_goods_html_parameter_order_is_fixed() -> None:
    url = f"https://temu.com/goods.html?sku_id={SKU}&goods_id={PID}"
    assert MarketplaceRegistry.clean_url(url) == f"{CANON_GOODS}&sku_id={SKU}"


# Each row is an unsafe slug (raw text placed before "-g-<id>.html" in the path).
_UNSAFE_SLUGS = [
    pytest.param("товар", id="raw_cyrillic"),
    pytest.param("café", id="raw_latin_non_ascii"),
    pytest.param("a%0Ab", id="pct_newline"),
    pytest.param("a%0db", id="pct_cr"),
    pytest.param("a%2Fb", id="pct_slash"),
    pytest.param("a%2fb", id="pct_slash_lower"),
    pytest.param("a%5Cb", id="pct_backslash"),
    pytest.param("a%00b", id="pct_nul"),
    pytest.param("a%1Fb", id="pct_control"),
    pytest.param("a%7Fb", id="pct_del"),
    pytest.param("a%20b", id="pct_space"),
    pytest.param("a%25b", id="pct_percent"),
    pytest.param("a%252Fb", id="pct_double_encoding"),
    pytest.param("a%3Fb", id="pct_question"),
    pytest.param("a%23b", id="pct_hash"),
    pytest.param("a%ZZb", id="pct_malformed"),
    pytest.param("a%", id="pct_dangling"),
    pytest.param("a%C3", id="pct_truncated_utf8"),
    pytest.param("a%FFb", id="pct_invalid_utf8"),
    pytest.param("a b", id="raw_space"),
    pytest.param("a(b)", id="parens"),
    pytest.param("a;b", id="semicolon"),
    pytest.param("a<b", id="angle"),
    pytest.param("a'b", id="quote"),
    pytest.param("..", id="dotdot"),
    pytest.param("a..b", id="dotdot_inside"),
    pytest.param("a" * 201, id="over_long"),
]


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
@pytest.mark.parametrize("slug", _UNSAFE_SLUGS)
def test_unsafe_slug_is_not_a_product_link_and_gets_generic_cleaning(host: str, slug: str) -> None:
    url = f"https://{host}/{slug}-g-{PID}.html?spm=x&utm_source=y"
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, BaseMarketplaceRule)
    assert rule.product_identity(url) is None
    cleaned = rule.clean_url(url)
    assert cleaned == BaseMarketplaceRule.clean_url(rule, url)  # generic result only
    assert "utm_source" not in cleaned
    assert cleaned.startswith(f"https://{host}/")  # host not rewritten to the canonical one
    assert "sku_id" not in cleaned and "goods_id" not in cleaned
    assert not cleaned.startswith("https://www.temu.com/-g-")


_SAFE_SLUGS = ["a" * 200, "x-y_z.w~v", "caf%C3%A9", "%D1%82%D0%BE%D0%B2%D0%B0%D1%80"]


@pytest.mark.parametrize("slug", _SAFE_SLUGS)
def test_safe_slug_boundaries_are_accepted_and_kept(slug: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(f"https://temu.com/es/{slug}-g-{PID}.html?spm=x")
    assert cleaned == f"https://www.temu.com/{slug}-g-{PID}.html"
    assert MarketplaceRegistry.clean_url(cleaned) == cleaned
    assert cleaned.isascii()


@pytest.mark.asyncio
async def test_unsafe_slug_link_degrades_without_network_and_is_left_alone() -> None:
    url = f"https://temu.com/a%0Ab-g-{PID}.html?utm_source=y"
    preview = await _preview(url, {})  # empty route: any request is an unknown route
    assert preview.is_fallback is True
    assert preview.fallback_reason == "not_a_product_link"
    assert preview.store_name == "Temu"
    assert preview.url == f"https://temu.com/a%0Ab-g-{PID}.html"


_IDEMPOTENCE_LINKS = [
    f"https://temu.com/es/{SLUG}-g-{PID}.html?spm=x&sku_id={SKU}",
    f"https://www.temu.com/{SLUG}-g-{PID}.html/",
    f"https://temu.com/uk-en/-g-{PID}.html?skuId={SKU}",
    f"https://www.temu.com/-g-{PID}.html#f",
    f"https://temu.com/de/goods.html?goods_id={PID}&spm=x",
    f"https://www.temu.com/goods.html?GOODS_ID={PID}&skuId={SKU}&goods_id=1",
    f"https://temu.com/a-g-12345678-g-{PID}.html",
    f"https://temu.com/caf%C3%A9-g-{PID}.html?x=1",
]


@pytest.mark.parametrize("url", _IDEMPOTENCE_LINKS)
def test_clean_url_is_idempotent_and_identity_is_consistent(url: str) -> None:
    rule = _rule()
    cleaned = rule.clean_url(url)
    assert rule.clean_url(cleaned) == cleaned
    assert rule.product_identity(url) is not None
    assert rule.product_identity(cleaned) == rule.product_identity(url)
    assert cleaned.startswith("https://www.temu.com/") and "#" not in cleaned


def test_goods_id_key_is_kept_not_logged_as_removed(caplog: pytest.LogCaptureFixture) -> None:
    url = f"https://temu.com/goods.html?spm=secret-spm-val&goods_id={PID}&sku_id={SKU}&x=1"
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(url)
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert _extra(records[0], "removed_keys") == ["spm", "x"]
    text = _record_text(records[0])
    assert "secret-spm-val" not in text
    assert PID not in text and SKU not in text


@pytest.mark.parametrize("url", _IDEMPOTENCE_LINKS)
def test_no_empty_slug_rewrite_for_input_with_a_slug(url: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(url)
    had_slug = f"/{SLUG}-g-" in url or "/caf%C3%A9-g-" in url or "/a-g-12345678-g-" in url
    if had_slug:
        assert f"/-g-{PID}" not in cleaned
    if "goods.html" in url:
        assert "/goods.html?goods_id=" in cleaned and "-g-" not in cleaned


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("dirty", "expected"),
    [
        (f"https://temu.com/es/{SLUG}-g-{PID}.html?spm=x&sku_id={SKU}", CANON_SLUG_SKU),
        (f"https://temu.com/fr/goods.html?goods_id={PID}&spm=x&skuId={SKU}", CANON_GOODS_SKU),
        (f"https://www.temu.com/-g-{PID}.html?spm=x", CANON),
    ],
)
async def test_service_fetches_and_stores_exactly_the_kept_form(dirty: str, expected: str) -> None:
    # The only route is the expected URL: an empty-slug rewrite would be an unknown route.
    preview = await _preview(dirty, {expected: _ok(_page())})
    assert preview.is_fallback is False
    assert preview.url == expected
    assert preview.title == "Target product"


@pytest.mark.asyncio
async def test_redirect_to_other_slug_of_same_product_is_followed() -> None:
    target = f"https://www.temu.com/other-slug-g-{PID}.html"
    preview = await _preview(CANON_SLUG, {CANON_SLUG: _redirect(target), target: _ok(_page())})
    assert preview.is_fallback is False
    assert preview.url == CANON_SLUG


@pytest.mark.asyncio
async def test_cache_key_is_the_kept_form_and_hit_is_used() -> None:
    config = _config({})  # a network request would be an unknown route
    cache = PreviewCache()
    metadata = ExtractedMetadata(title="Cached product", price=9.99, currency="USD")
    cache.entries[f"{config.cache_identity}:{CANON_SLUG_SKU}"] = CacheEntry(
        metadata, (CANON_SLUG_SKU,), 10**12
    )
    service = ItemPreviewService(routes=config, cache=cache)
    dirty = f"https://temu.com/es/{SLUG}-g-{PID}.html?spm=x&sku_id={SKU}"
    preview = await service.fetch_preview(dirty)
    assert preview.is_fallback is False
    assert preview.title == "Cached product"
    assert preview.url == CANON_SLUG_SKU


@pytest.mark.parametrize(
    "url",
    [
        "https://temu.com/" + "a-g-" * 25_000 + ".html",
        "https://temu.com/" + "-g-1" * 25_000,
        "https://temu.com/" + "%" * 100_000 + f"-g-{PID}.html",
        "https://temu.com/" + "a" * 100_000 + f"-g-{PID}.html",
        "https://temu.com/" + "es/" * 33_000 + f"x-g-{PID}.html",
        f"https://temu.com/goods.html?{'goods_id=1&' * 10_000}",
    ],
)
def test_adversarial_inputs_stay_linear_and_are_not_product_links(url: str) -> None:
    import time

    rule = _rule()
    started = time.perf_counter()
    assert rule.product_identity(url) is None
    rule.clean_url(url)
    assert time.perf_counter() - started < 2.0
