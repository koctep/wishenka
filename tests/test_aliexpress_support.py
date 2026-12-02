"""Automated failing repro for WISHENKA-411: AliExpress link parsing support.

Offline only: cassettes and inline HTML, DNS is stubbed per host, no live network.
Literal "before" values (out-of-scope hosts, other stores, guards) were measured on the
unmodified code and are pinned here verbatim.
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
from wishenka.items.cassettes import Cassette, cassette_replay_routes
from wishenka.items.exceptions import SSRFBlockedError, SSRFError
from wishenka.items.fetcher import PreviewTransportConfig, offline_replay_route
from wishenka.items.marketplaces import MarketplaceRegistry
from wishenka.items.models import ExtractedMetadata
from wishenka.items.parser import HtmlMetadataExtractor, derive_store_name
from wishenka.items.schemas import ItemPreviewDTO
from wishenka.items.service import CHALLENGE_SIGNATURES, ItemPreviewService
from wishenka.items.ssrf import clear_dns_cache, resolve_and_validate_host

pytestmark = pytest.mark.timeout(15)

CASSETTES_DIR = Path(__file__).resolve().parent / "cassettes" / "marketplaces"
PID = "1005005123456789"
OTHER_PID = "1005009876543210"
SKU = "12000032123456"
CANON = f"https://www.aliexpress.com/item/{PID}.html"
CANON_SKU = f"{CANON}?sku_id={SKU}"
IN_SCOPE_HOSTS = (
    "aliexpress.com",
    "www.aliexpress.com",
    "ru.aliexpress.com",
    "aliexpress.ru",
    "www.aliexpress.ru",
)

# Hosts the dedicated DNS patch treats as public. Literal IPs (127.0.0.1) are NOT here: they go
# to the real SSRF resolver, so the redirect-to-loopback test really exercises the block.
_PUBLIC_HOSTS = frozenset(
    {
        *IN_SCOPE_HOSTS,
        "login.aliexpress.com",
        "m.aliexpress.com",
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


Responses = Mapping[str, tuple[int, Mapping[str, str], bytes]]


def _routes(responses: Responses) -> PreviewTransportConfig:
    return PreviewTransportConfig(default=offline_replay_route(responses), mounts={})


def _ok(html: str) -> tuple[int, Mapping[str, str], bytes]:
    return (200, HTML_HEADERS, html.encode())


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
        '<meta property="og:image" content="https://ae01.alicdn.com/kf/target.jpg">'
        '<script type="application/ld+json">{"@type":"Product","name":"'
        + title
        + '","offers":{"price":"12.34","priceCurrency":"USD"}}</script></head></html>'
    )


def _extract(html: str, url: str = CANON) -> ExtractedMetadata:
    return HtmlMetadataExtractor.extract(html, url)


async def _preview(raw: str, responses: Responses) -> Any:
    return await ItemPreviewService().fetch_preview(raw, routes=_routes(responses))


# 1. Hosts and scope ----------------------------------------------------------


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
def test_in_scope_hosts_have_rule_and_store_name(host: str) -> None:
    url = f"https://{host}/item/{PID}.html"
    assert MarketplaceRegistry.get_rule(url) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "AliExpress"


def test_bare_domain_finds_rule() -> None:
    assert MarketplaceRegistry.get_rule("aliexpress.ru") is not None


# 2. Out-of-scope guard (green before and after, literals measured on unmodified code) ----

GROUP_A = (
    "www.ru.aliexpress.com",
    "www.www.aliexpress.com",
    "m.aliexpress.com",
    "a.aliexpress.com",
    "es.aliexpress.com",
    "fr.aliexpress.com",
    "login.aliexpress.com",
    "star.aliexpress.com",
)
GROUP_B = {
    "aliexpress.us": "aliexpress.us",
    "notaliexpress.com": "notaliexpress.com",
    "aliexpress.com.evil.example": "aliexpress.com.evil.example",
}
OUT_OF_SCOPE = [(h, "AliExpress") for h in GROUP_A] + list(GROUP_B.items())


@pytest.mark.parametrize(("host", "parser_store"), OUT_OF_SCOPE)
def test_out_of_scope_hosts_keep_previous_behavior(host: str, parser_store: str) -> None:
    url = f"https://{host}/item/{PID}.html?spm=x"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == url
    assert derive_store_name(url) == parser_store
    # No marketplace-level store name for any of them (only the suffix-based parser names).
    assert MarketplaceRegistry.derive_store_name(url) is None
    # Page without a currency keeps the legacy default.
    meta = _extract(_og("12.34"), url)
    assert meta.price == 12.34
    assert meta.currency == "RUB"


def test_out_of_scope_bare_www_ru_domain_has_no_rule() -> None:
    assert MarketplaceRegistry.get_rule("www.ru.aliexpress.com") is None


@pytest.mark.asyncio
async def test_out_of_scope_host_service_processes_page_as_before() -> None:
    url = f"https://m.aliexpress.com/item/{PID}.html"
    preview = await _preview(url, {url: _ok(_page())})
    assert preview.is_fallback is False
    assert preview.title == "Target product"
    assert preview.price == 12.34


# 3-7. Canonical form ---------------------------------------------------------

PATHS = (
    f"/item/{PID}.html",
    f"/item/{PID}.html/",
    f"/item/some-slug/{PID}.html",
    f"/i/{PID}.html",
)
NOISE = (
    "spm=a2g0o.productlist",
    "pdp_npi=4",
    "gatewayAdapt=glo2esp",
    "algo_pvid=x",
    "aff_fcid=y",
    "utm_source=z",
    "_t=1",
    "sk=1",
    "sourceType=2",
    "channel=c",
)
ALL_NOISE = "&".join(NOISE)


def _table() -> list[str]:
    urls: list[str] = []
    for hi, host in enumerate(IN_SCOPE_HOSTS):
        for pi, path in enumerate(PATHS):
            urls.append(f"https://{host}{path}?{NOISE[(hi + pi) % len(NOISE)]}")
            urls.append(f"https://{host}{path}?{ALL_NOISE}")
            urls.append(f"https://{host}{path}?{NOISE[pi]}#reviews")
    return urls


CLEAN_TABLE = _table()


@pytest.mark.parametrize("url", CLEAN_TABLE)
def test_clean_url_canonicalizes_product_links(url: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == CANON
    assert MarketplaceRegistry.clean_url(cleaned) == cleaned


def _variant_table() -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for host in IN_SCOPE_HOSTS:
        base = f"https://{host}/item/{PID}.html"
        rows += [
            (f"{base}?sku_id={SKU}&spm=x&gatewayAdapt=glo2rus", CANON_SKU),
            (f"{base}?skuId={SKU}", CANON_SKU),
            (f"{base}?SKU_ID={SKU}", CANON_SKU),
            (f"{base}?sku_id=abc", CANON),
            (f"{base}?sku_id=", CANON),
            (f"{base}?sku_id=abc&sku_id=111&sku_id=222", f"{CANON}?sku_id=111"),
        ]
    return rows


VARIANT_TABLE = _variant_table()


@pytest.mark.parametrize(("url", "expected"), VARIANT_TABLE)
def test_clean_url_keeps_numeric_variant_only(url: str, expected: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == expected
    assert MarketplaceRegistry.clean_url(cleaned) == cleaned


def test_regional_collapse_yields_exactly_one_string() -> None:
    plain = {MarketplaceRegistry.clean_url(u) for u in CLEAN_TABLE}
    assert plain == {CANON}
    variants = {
        MarketplaceRegistry.clean_url(u) for u, expected in VARIANT_TABLE if expected == CANON_SKU
    }
    assert variants == {CANON_SKU}


def test_canonical_links_are_fixed_points() -> None:
    assert MarketplaceRegistry.clean_url(CANON) == CANON
    assert MarketplaceRegistry.clean_url(CANON_SKU) == CANON_SKU


@pytest.mark.parametrize(
    "url",
    [
        f"http://aliexpress.ru/item/{PID}.html",
        f"HTTPS://WWW.ALIEXPRESS.COM/item/{PID}.html",
        f"https://ru.aliexpress.com/item/{PID}.html?x=1#f",
    ],
)
def test_clean_url_normalizes_scheme_host_fragment(url: str) -> None:
    assert MarketplaceRegistry.clean_url(url) == CANON


@pytest.mark.parametrize("pid", ["0005005123456789", "12345678", "12345678901234567890"])
def test_product_id_is_copied_verbatim(pid: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(f"https://ru.aliexpress.com/item/{pid}.html?spm=x")
    assert cleaned == f"https://www.aliexpress.com/item/{pid}.html"


# 8. Non-product links on in-scope hosts --------------------------------------

NON_PRODUCT_PATHS = (
    "/",
    "/wholesale?SearchText=x",
    "/w/wholesale-phone.html",
    "/category/100003109/dresses.html",
    "/store/1234567",
    "/p/foo/index.html",
    "/item/abc.html",
    f"/item/{PID}.txt",
    f"/gcp/campaign?productIds={PID}",
    "/af/x.html",
)


def _non_product_urls() -> list[str]:
    urls = []
    for i, path in enumerate(NON_PRODUCT_PATHS):
        host = IN_SCOPE_HOSTS[i % len(IN_SCOPE_HOSTS)]
        urls.append(f"https://{host}{path}{'&' if '?' in path else '?'}spm=x")
    return urls


NON_PRODUCT_URLS = _non_product_urls()


@pytest.mark.parametrize("url", NON_PRODUCT_URLS)
def test_non_product_links_use_generic_cleaning(url: str) -> None:
    # Pinned on unmodified code: generic cleaning leaves these links as they are.
    cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == url
    assert cleaned != CANON


@pytest.mark.parametrize("url", NON_PRODUCT_URLS)
def test_non_product_links_on_in_scope_hosts_still_get_rule_and_store(url: str) -> None:
    assert MarketplaceRegistry.get_rule(url) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "AliExpress"


# 9. Credentials / bad port / logging -----------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"https://user:secretpw@www.aliexpress.com/item/{PID}.html?spm=secretval",
        f"https://www.aliexpress.com:bad/item/{PID}.html?spm=secretval",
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


def test_clean_logs_removed_param_names_not_values(caplog: pytest.LogCaptureFixture) -> None:
    url = f"https://aliexpress.ru/item/{PID}.html?spm=secretval&gatewayAdapt=glo2esp"
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(url)
    records = [r for r in caplog.records if getattr(r, "event", None) == "marketplace_url_cleaned"]
    assert len(records) == 1
    removed = set(records[0].removed_keys)  # type: ignore[attr-defined]
    assert {"spm", "gatewayAdapt"} <= removed
    assert "secretval" not in caplog.text
    assert "glo2esp" not in caplog.text


# 10-15. Price and currency (extractor level, base_url=CANON) -----------------


@pytest.mark.parametrize(
    ("html", "price", "currency"),
    [
        (_ld({"price": "12.34", "priceCurrency": "USD"}), 12.34, "USD"),
        (_og("12.34", "USD"), 12.34, "USD"),
        (_og("1 234,56 руб."), 1234.56, "RUB"),
        (_og("12,34 €"), 12.34, "EUR"),
        (_og("₽ 1 234"), 1234, "RUB"),
        (_og("US $12.34"), 12.34, "USD"),
    ],
    ids=["ld_usd", "og_usd", "rub_word", "eur", "ruble_sign", "us_dollar"],
)
def test_explicit_currency_prices(html: str, price: float, currency: str) -> None:
    meta = _extract(html)
    assert meta.price == price
    assert meta.currency == currency


AMBIGUOUS = [
    pytest.param(_og("12.34"), id="no_currency"),
    pytest.param(_og("$12.34"), id="dollar_prefix"),
    pytest.param(_og("12,34 $"), id="dollar_suffix"),
    pytest.param(_og("R$ 12"), id="r_dollar"),
    pytest.param(_og("A $12"), id="a_dollar"),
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
        (_og("R$ 12"), 12, "USD"),
        (_og("A $12"), 12, "USD"),
        (_og("¥ 100"), 100, "CNY"),
        (_ld({"price": "12.34", "priceCurrency": "???"}), 12.34, "RUB"),
    ],
    ids=["no_currency", "dollar_prefix", "dollar_suffix", "r_dollar", "a_dollar", "yen", "unknown"],
)
def test_other_stores_keep_currency_guessing(html: str, price: float, currency: str) -> None:
    # Guard (measured on unmodified code): non-AliExpress behavior must not change.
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
    pytest.param(
        {
            "@type": "Offer",
            "priceSpecification": [
                {"@type": "UnitPriceSpecification", "price": "5", "priceCurrency": _USD},
                {"@type": "UnitPriceSpecification", "price": "9", "priceCurrency": _USD},
            ],
        },
        id="price_specs_differ",
    ),
]


@pytest.mark.parametrize("offers", MULTI_PRICE)
def test_multiple_prices_empty_both_fields(offers: Any) -> None:
    meta = _extract(_ld(offers))
    assert meta.price is None
    assert meta.currency is None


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
            {
                "@type": "Offer",
                "priceSpecification": [
                    {
                        "@type": "UnitPriceSpecification",
                        "priceType": "https://schema.org/ListPrice",
                        "price": "20",
                        "priceCurrency": _USD,
                    },
                    {"@type": "UnitPriceSpecification", "price": "12", "priceCurrency": _USD},
                ],
            },
            12,
            id="list_price_ignored",
        ),
        pytest.param(
            {
                "@type": "Offer",
                "priceSpecification": [
                    {
                        "@type": "UnitPriceSpecification",
                        "priceType": "https://schema.org/StrikethroughPrice",
                        "price": "20",
                        "priceCurrency": _USD,
                    },
                    {"@type": "UnitPriceSpecification", "price": "12", "priceCurrency": _USD},
                ],
            },
            12,
            id="strikethrough_ignored",
        ),
        pytest.param(
            {
                "@type": "Offer",
                "priceSpecification": [
                    {
                        "@type": "UnitPriceSpecification",
                        "priceType": "https://schema.org/SRP",
                        "price": "20",
                        "priceCurrency": _USD,
                    },
                    {"@type": "UnitPriceSpecification", "price": "12", "priceCurrency": _USD},
                ],
            },
            12,
            id="srp_ignored",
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
        '<meta property="og:image" content="https://ae01.alicdn.com/kf/a.jpg">'
        '<script type="application/ld+json">{"@type":"Product","name":"Only title",'
        '"offers":{"priceCurrency":"USD"}}</script></head></html>'
    )
    meta = _extract(html)
    assert meta.price is None
    assert meta.currency is None
    assert meta.title == "Only title"
    assert meta.image_url == "https://ae01.alicdn.com/kf/a.jpg"


# 16. Store name ----------------------------------------------------------------

_SITE_NAME = '<html><head><meta property="og:site_name" content="AliExpress.ru"></head></html>'
_BRAND = (
    '<html><head><script type="application/ld+json">{"@type":"Product","name":"X",'
    '"brand":{"@type":"Brand","name":"Xiaomi"}}</script></head></html>'
)


@pytest.mark.parametrize("host", IN_SCOPE_HOSTS)
@pytest.mark.parametrize("html", [_SITE_NAME, _BRAND], ids=["og_site_name", "brand"])
def test_rule_store_name_beats_page_names(host: str, html: str) -> None:
    assert _extract(html, f"https://{host}/item/{PID}.html").store_name == "AliExpress"


def test_other_store_og_site_name_still_wins() -> None:
    html = '<html><head><meta property="og:site_name" content="Ozon Shop"></head></html>'
    assert _extract(html, "https://www.ozon.ru/product/x-1/").store_name == "Ozon Shop"


def test_out_of_scope_host_og_site_name_still_wins() -> None:
    html = '<html><head><meta property="og:site_name" content="AliExpress Mobile"></head></html>'
    meta = _extract(html, f"https://m.aliexpress.com/item/{PID}.html")
    assert meta.store_name == "AliExpress Mobile"


# 17-18. Service wiring ---------------------------------------------------------


@pytest.mark.asyncio
async def test_service_requests_and_returns_canonical_url() -> None:
    dirty = f"https://ru.aliexpress.com/item/slug/{PID}.html?sku_id={SKU}&spm=x"
    preview = await _preview(dirty, {CANON_SKU: _ok(_page())})
    assert preview.is_fallback is False
    assert preview.url == CANON_SKU
    assert preview.store_name == "AliExpress"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("raw", "cleaned"),
    [
        (
            "Красные туфли https://www.aliexpress.com/category/100003109/dresses.html",
            "https://www.aliexpress.com/category/100003109/dresses.html",
        ),
        ("https://aliexpress.ru/", "https://aliexpress.ru/"),
    ],
)
async def test_non_product_link_degrades_without_network(raw: str, cleaned: str) -> None:
    preview = await _preview(raw, {})  # empty route: any request raises CassetteMissError
    assert preview.is_fallback is True
    assert preview.fallback_reason == "not_a_product_link"
    assert preview.store_name == "AliExpress"
    assert preview.url == cleaned
    assert preview.title == ("Красные туфли" if raw.startswith("Красные") else None)
    assert preview.price is None
    assert preview.image_url is None


# 19. Redirects -----------------------------------------------------------------


def _redirect(target: str) -> tuple[int, Mapping[str, str], bytes]:
    return (302, {"location": target}, b"")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"https://aliexpress.ru/item/{PID}.html",
        f"https://aliexpress.ru/item/{PID}.html/?spm=x",
    ],
)
async def test_redirect_between_allowed_hosts_same_product_is_followed(target: str) -> None:
    dirty = f"https://ru.aliexpress.com/item/slug/{PID}.html?spm=x"
    responses = {CANON: _redirect(target), target: _ok(_page())}
    preview = await _preview(dirty, responses)
    assert preview.is_fallback is False
    assert preview.url == CANON
    assert preview.title == "Target product"
    assert preview.price == 12.34
    assert preview.currency == "USD"
    assert preview.store_name == "AliExpress"


OFF_PRODUCT_TARGETS = [
    pytest.param("https://www.aliexpress.com/", id="home"),
    pytest.param("https://login.aliexpress.com/user/login.htm", id="login_host"),
    pytest.param(f"https://m.aliexpress.com/item/{PID}.html", id="mobile_host_same_pid"),
    pytest.param(f"https://www.aliexpress.com/item/{OTHER_PID}.html", id="other_product"),
    pytest.param("https://www.aliexpress.com/_____tmd_____/punish", id="punish_page"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("target", OFF_PRODUCT_TARGETS)
async def test_redirect_off_product_degrades(target: str) -> None:
    responses = {CANON: _redirect(target), target: _ok(_page("Foreign page"))}
    preview = await _preview(CANON, responses)
    assert preview.is_fallback is True
    assert preview.fallback_reason == "redirected_off_product"
    assert preview.url == CANON
    assert preview.store_name == "AliExpress"
    assert preview.title is None
    assert preview.price is None
    assert preview.image_url is None


# 20. SSRF on redirect (guard, green before and after) --------------------------


@pytest.mark.asyncio
async def test_dns_stub_does_not_allow_loopback() -> None:
    patched = vars(fetcher_module)["resolve_and_validate_host"]  # the autouse stub
    with pytest.raises(SSRFBlockedError):
        await patched("127.0.0.1", 80)
    assert await patched("www.aliexpress.com", 443) == ["8.8.8.8"]


@pytest.mark.asyncio
async def test_redirect_to_loopback_is_ssrf_blocked() -> None:
    # No route for http://127.0.0.1/ on purpose: reaching it would mean the block failed.
    preview = await _preview(CANON, {CANON: _redirect("http://127.0.0.1/")})
    assert preview.is_fallback is True
    assert preview.fallback_reason == "ssrf_blocked"


# 21. Anti-bot ------------------------------------------------------------------


def _assert_degraded(preview: Any) -> None:
    assert preview.is_fallback is True
    assert preview.fallback_reason == "anti_bot_challenge"
    assert preview.store_name == "AliExpress"
    assert preview.url == CANON
    assert preview.title is None


@pytest.mark.asyncio
async def test_antibot_cassette_degrades_with_store_and_canonical_url() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "aliexpress_antibot.yaml")
    dirty = f"https://ru.aliexpress.com/item/slug/{PID}.html?spm=x&utm_source=share"
    preview = await ItemPreviewService().fetch_preview(
        dirty, routes=cassette_replay_routes(cassette)
    )
    _assert_degraded(preview)


@pytest.mark.asyncio
@pytest.mark.parametrize("token", ["x5secdata", "_____tmd_____", "baxia-dialog"])
async def test_antibot_200_ok_with_signature_degrades(token: str) -> None:
    body = (
        "<html><head><title>Captcha Interception</title></head><body>"
        f'<div id="{token}">please slide to verify</div></body></html>'
    )
    preview = await _preview(CANON, {CANON: _ok(body)})
    _assert_degraded(preview)


@pytest.mark.asyncio
async def test_antibot_503_degrades() -> None:
    body = b"<html><body>Service Unavailable</body></html>"
    preview = await _preview(CANON, {CANON: (503, HTML_HEADERS, body)})
    assert preview.is_fallback is True
    assert preview.store_name == "AliExpress"
    assert preview.url == CANON


@pytest.mark.parametrize("signature", ["_____tmd_____", "x5secdata", "baxia-dialog"])
def test_aliexpress_signatures_are_registered(signature: str) -> None:
    assert signature in CHALLENGE_SIGNATURES


def test_product_cassette_body_contains_no_challenge_signature() -> None:
    body = Cassette.load(CASSETTES_DIR / "aliexpress_product.yaml").interactions[0].response.body
    lowered = body.lower()
    assert [sig for sig in CHALLENGE_SIGNATURES if sig in lowered] == []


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
    assert preview.store_name == "AliExpress"


# 23. Product cassette ----------------------------------------------------------


@pytest.mark.asyncio
async def test_product_cassette_extracts_fields() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "aliexpress_product.yaml")
    dirty = (
        f"https://ru.aliexpress.com/item/slug/{PID}.html?sku_id={SKU}&spm=x&gatewayAdapt=glo2rus"
    )
    preview = await ItemPreviewService().fetch_preview(
        dirty, routes=cassette_replay_routes(cassette)
    )
    assert preview.is_fallback is False
    assert preview.fallback_reason is None
    assert preview.url == CANON_SKU
    assert preview.title == "Wireless Bluetooth Earphones TWS"
    assert preview.price == 23.99
    assert preview.currency == "USD"
    assert preview.image_url == "https://ae01.alicdn.com/kf/Sa1b2c3earphones.jpg"
    assert preview.store_name == "AliExpress"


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


class _PlainRule:
    """Third-party style rule without any of the new optional attributes."""

    domains = ("plain.example",)
    store_name = "Plain"
    store_icon_url = None

    def matches(self, domain: str) -> bool:
        return domain == "plain.example"

    def clean_url(self, url: str) -> str:
        return url

    def product_identity(self, url: str) -> str | None:
        raise AssertionError("identity check must not run for rules without requires_product_url")


@pytest.mark.asyncio
async def test_service_skips_identity_check_for_rules_without_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rule = _PlainRule()
    monkeypatch.setattr(
        MarketplaceRegistry,
        "get_rule",
        staticmethod(lambda url_or_domain: rule if "plain.example" in url_or_domain else None),
    )
    url = "https://plain.example/p/1"
    preview = await _preview(url, {url: _ok(_page())})
    assert preview.is_fallback is False
    assert preview.title == "Target product"
    assert preview.price == 12.34


# 25-26. Currency defaults and degraded DTOs ------------------------------------


def test_currency_defaults_unchanged() -> None:
    assert ExtractedMetadata().currency == DEFAULT_CURRENCY
    assert ItemPreviewDTO().currency == DEFAULT_CURRENCY
    assert DEFAULT_CURRENCY == "RUB"


@pytest.mark.asyncio
async def test_other_store_fallback_keeps_default_currency() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "ozon_antibot.yaml")
    uri = cassette.interactions[0].request.uri
    preview = await ItemPreviewService().fetch_preview(uri, routes=cassette_replay_routes(cassette))
    assert preview.is_fallback is True
    assert preview.currency == "RUB"


@pytest.mark.asyncio
async def test_degraded_antibot_dto_has_no_price_and_default_currency() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "aliexpress_antibot.yaml")
    preview = await ItemPreviewService().fetch_preview(
        CANON, routes=cassette_replay_routes(cassette)
    )
    assert preview.is_fallback is True
    assert preview.fallback_reason == "anti_bot_challenge"
    assert preview.price is None
    assert preview.currency == "RUB"


@pytest.mark.asyncio
async def test_degraded_non_product_dto_has_no_price_and_default_currency() -> None:
    preview = await _preview("https://aliexpress.ru/", {})
    assert preview.fallback_reason == "not_a_product_link"
    assert preview.price is None
    assert preview.currency == "RUB"


@pytest.mark.asyncio
async def test_degraded_redirect_dto_has_no_price_and_default_currency() -> None:
    target = "https://www.aliexpress.com/"
    preview = await _preview(CANON, {CANON: _redirect(target), target: _ok(_page())})
    assert preview.fallback_reason == "redirected_off_product"
    assert preview.price is None
    assert preview.currency == "RUB"


# 25. Observability (caplog; assertions scoped to the specific records) -----------------


def _events(caplog: pytest.LogCaptureFixture, event: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if getattr(r, "event", None) == event]


def _record_text(record: logging.LogRecord) -> str:
    """Message plus every extra value of a record (scoped, ignores other events)."""
    base = vars(logging.makeLogRecord({}))
    extras = {k: v for k, v in vars(record).items() if k not in base}
    return record.getMessage() + " " + repr(extras)


def _extra(record: logging.LogRecord, key: str) -> Any:
    return getattr(record, key)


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
        _extract(_ld(offers))
    records = _events(caplog, "strict_price_dropped")
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG
    assert _extra(records[0], "reason") == "ambiguous_price"
    assert _extra(records[0], "url_domain") == "aliexpress.com"
    text = _record_text(records[0])
    assert "5.55" not in text
    assert "9.99" not in text


@pytest.mark.parametrize("raw", ["12.34", "$77.77"])
def test_obs_ambiguous_currency_logs_reason_without_values(
    raw: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        _extract(_og(raw))
    records = _events(caplog, "strict_price_dropped")
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG
    assert _extra(records[0], "reason") == "ambiguous_currency"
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
    text = _record_text(records[0])
    assert "20.20" not in text
    assert "12.12" not in text


def test_obs_clean_extraction_and_other_stores_emit_no_strict_events(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        _extract(_og("12.34", "USD"))
        _extract(_og("12.34"), "https://www.ozon.ru/product/x-1/")
        _extract(_og("5,00 €"), "https://www.ozon.ru/product/x-1/")
    assert not [r for r in caplog.records if str(getattr(r, "event", "")).startswith("strict_")]


def test_obs_url_cleaned_logs_param_names_not_values(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(f"{CANON}?spm=secret-val&sku_id={SKU}&utm_source=zzz-val")
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    assert _extra(records[0], "url_domain") == "aliexpress"
    assert _extra(records[0], "removed_params_count") == 2
    assert _extra(records[0], "removed_keys") == ["spm", "utm_source"]
    text = _record_text(records[0])
    assert "secret-val" not in text
    assert "zzz-val" not in text
    assert SKU not in text


@pytest.mark.asyncio
async def test_obs_non_product_link_event(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        await _preview("https://aliexpress.ru/wholesale?SearchText=secret-q", {})
    records = _events(caplog, "item_preview_non_product_link")
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    assert _extra(records[0], "fallback_reason") == "not_a_product_link"
    assert _extra(records[0], "url_domain") == "aliexpress.ru"
    assert "input_type" in vars(records[0])
    text = _record_text(records[0])
    assert "secret-q" not in text
    assert "SearchText" not in text


@pytest.mark.asyncio
async def test_obs_redirect_off_product_event(caplog: pytest.LogCaptureFixture) -> None:
    target = f"https://login.aliexpress.com/user/login.htm?return={OTHER_PID}&k=secret-r"
    responses = {CANON: _redirect(target), target: _ok(_page())}
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        await _preview(CANON, responses)
    records = _events(caplog, "item_preview_redirect_rejected")
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    assert _extra(records[0], "fallback_reason") == "redirected_off_product"
    assert _extra(records[0], "url_domain") == "aliexpress.com"
    assert _extra(records[0], "response_domain") == "login.aliexpress.com"
    text = _record_text(records[0])
    assert "secret-r" not in text
    assert OTHER_PID not in text
    assert PID not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("token", ["x5secdata", "_____tmd_____", "baxia-dialog"])
async def test_obs_antibot_signature_hit_reuses_existing_events(
    token: str, caplog: pytest.LogCaptureFixture
) -> None:
    body = f'<html><body><div id="{token}">verify</div></body></html>'
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        await _preview(CANON, {CANON: _ok(body)})
    for event, level in (
        ("item_preview_anti_bot", logging.WARNING),
        ("anti_bot_challenge_detected", logging.INFO),
    ):
        records = _events(caplog, event)
        assert len(records) == 1
        assert records[0].levelno == level
        assert _extra(records[0], "fallback_reason") == "anti_bot_challenge"
        assert _extra(records[0], "url_domain") == "aliexpress.com"
        assert _extra(records[0], "status_code") == 200
        assert "verify" not in _record_text(records[0])
