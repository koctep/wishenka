"""Offline WISHENKA-414 tests for El Corte Inglés link parsing and preview support.

HTML and cassettes are synthetic, not recorded from the live site.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from wishenka.currency import DEFAULT_CURRENCY
from wishenka.items import marketplaces
from wishenka.items.cassettes import Cassette, cassette_replay_routes
from wishenka.items.exceptions import SSRFError
from wishenka.items.fetcher import PreviewTransportConfig, offline_replay_route
from wishenka.items.marketplaces import MarketplaceRegistry
from wishenka.items.parser import HtmlMetadataExtractor, derive_store_name
from wishenka.items.service import ItemPreviewService
from wishenka.items.ssrf import clear_dns_cache, resolve_and_validate_host

pytestmark = pytest.mark.timeout(15)

CASSETTES_DIR = Path(__file__).resolve().parent / "cassettes" / "marketplaces"
RETAIL_PATH = "/electronica/A54773733-auriculares/"
MP_PATH = "/moda-mujer/MP_0470146_8004399334601-vestido/"
SUPER_PATH = "/supermercado/p/01101234567890-leche/"
BASE = "https://www.elcorteingles.es"
RETAIL_URL = BASE + RETAIL_PATH
HOSTS = ("elcorteingles.es", "www.elcorteingles.es")
PUBLIC_HOSTS = {
    *HOSTS,
    "m.elcorteingles.es",
    "viajes.elcorteingles.es",
    "plain.example",
}
HEADERS = {"content-type": "text/html; charset=utf-8"}
Responses = Mapping[str, tuple[int, Mapping[str, str], bytes]]


@pytest.fixture(autouse=True)
def _offline_dns(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    unexpected: list[str] = []

    async def resolve(host: str, port: int = 80) -> list[str]:
        if host in PUBLIC_HOSTS:
            return ["8.8.8.8"]
        if host.replace(".", "").isdigit() or ":" in host:
            return await resolve_and_validate_host(host, port)
        unexpected.append(host)
        raise SSRFError(f"unexpected DNS lookup in offline test: {host}")

    monkeypatch.setattr("wishenka.items.fetcher.resolve_and_validate_host", resolve)
    clear_dns_cache()
    yield
    MarketplaceRegistry.reset_to_defaults()
    assert unexpected == []


def _html(offers: Any, *, site_name: str = "Other") -> str:
    data = {"@type": "Product", "name": "Auriculares Sony", "offers": offers}
    return (
        '<html><head><meta property="og:title" content="Auriculares Sony">'
        f'<meta property="og:site_name" content="{site_name}">'
        '<meta property="og:image" content="https://plain.example/product.jpg">'
        '<script type="application/ld+json">' + json.dumps(data) + "</script></head></html>"
    )


def _offer(
    price: Any = "199.99",
    currency: str | None = "EUR",
    url: str | None = RETAIL_URL,
) -> dict[str, Any]:
    value: dict[str, Any] = {"@type": "Offer", "price": price}
    if currency is not None:
        value["priceCurrency"] = currency
    if url is not None:
        value["url"] = url
    return value


def _ok(body: str) -> tuple[int, Mapping[str, str], bytes]:
    return (200, HEADERS, body.encode())


async def _preview(url: str, responses: Responses) -> Any:
    routes = PreviewTransportConfig(default=offline_replay_route(responses), mounts={})
    return await ItemPreviewService().fetch_preview(url, routes=routes)


def _events(caplog: pytest.LogCaptureFixture, event: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if getattr(r, "event", None) == event]


# 1. Hosts and scope ----------------------------------------------------------


@pytest.mark.parametrize("host", HOSTS)
def test_recognizes_exact_hosts(host: str) -> None:
    url = f"https://{host}{RETAIL_PATH}"
    rule_cls = getattr(marketplaces, "ElCorteInglesRule", None)
    assert rule_cls is not None
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, rule_cls)
    assert MarketplaceRegistry.get_rule(host) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "El Corte Inglés"
    assert derive_store_name(url) == "El Corte Inglés"


@pytest.mark.parametrize(
    "host",
    [
        "m.elcorteingles.es",
        "viajes.elcorteingles.es",
        "www.www.elcorteingles.es",
        "elcorteingles.pt",
        "elcorteingles.es.evil.example",
    ],
)
def test_out_of_scope_hosts_keep_generic_behavior(host: str) -> None:
    url = f"https://{host}{RETAIL_PATH}?stype=x&utm_source=y"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{host}{RETAIL_PATH}?stype=x"


# 2. Product URL recognition and clean_url ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            f"http://elcorteingles.es{RETAIL_PATH}"
            "?utm_source=ig&gclid=1&fbclid=2&stype=text&qt=a&parentCategoryId=9&ref=r&src=s&from=f",
            f"https://www.elcorteingles.es{RETAIL_PATH}",
        ),
        (
            f"https://www.elcorteingles.es{MP_PATH}?utm_medium=cpc&seller=abc&color=negro",
            f"https://www.elcorteingles.es{MP_PATH}?seller=abc&color=negro",
        ),
        (
            f"https://elcorteingles.es{SUPER_PATH}?gclid=123&variant=1L",
            f"https://www.elcorteingles.es{SUPER_PATH}?variant=1L",
        ),
        (
            f"https://www.elcorteingles.es{RETAIL_PATH}"
            "?talla=M&size=42&sku=S1&sku_id=S2&offer=O1#frag",
            f"https://www.elcorteingles.es{RETAIL_PATH}?talla=M&size=42&sku=S1&sku_id=S2&offer=O1",
        ),
    ],
)
def test_clean_url_normalizes_and_retains_variant_params(raw: str, expected: str) -> None:
    clean = MarketplaceRegistry.clean_url(raw)
    assert clean == expected
    assert MarketplaceRegistry.clean_url(clean) == clean
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, marketplaces.ElCorteInglesRule)
    assert rule.product_identity(raw) is not None
    assert rule.product_identity(raw) == rule.product_identity(clean)


def test_product_identity_distinguishes_products_and_variants() -> None:
    rule = MarketplaceRegistry.get_rule(RETAIL_URL)
    assert isinstance(rule, marketplaces.ElCorteInglesRule)
    other_product = f"{BASE}/electronica/A99999999-otro/"
    variant_a = f"{RETAIL_URL}?color=negro"
    variant_b = f"{RETAIL_URL}?color=blanco"
    assert rule.product_identity(RETAIL_URL) != rule.product_identity(other_product)
    assert rule.product_identity(variant_a) != rule.product_identity(variant_b)


def test_clean_url_logs_removed_keys_with_elcorteingles_domain(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(f"{RETAIL_URL}?utm_source=secret&stype=nav&color=rojo")
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].url_domain == "elcorteingles"  # type: ignore[attr-defined]
    assert set(records[0].removed_keys) == {"utm_source", "stype"}  # type: ignore[attr-defined]
    assert "secret" not in caplog.text


# 3. Non-product and unsafe URLs ----------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}/",
        f"{BASE}/electronica/",
        f"{BASE}/buscar/?q=tv",
        f"{BASE}/electronica/../A54773733-auriculares/",
        f"{BASE}/electronica/%2e%2e/A54773733-auriculares/",
        f"{BASE}/electronica/A54773733%00-auriculares/",
        f"https://www.elcorteingles.es:8080{RETAIL_PATH}",
        f"https://user:pass@www.elcorteingles.es{RETAIL_PATH}",
    ],
)
def test_non_product_or_unsafe_urls_have_no_identity(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    if isinstance(rule, marketplaces.BaseMarketplaceRule):
        assert rule.product_identity(url) is None


@pytest.mark.asyncio
async def test_non_product_url_degrades_without_network(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    from wishenka.items.fetcher import _ReplayTransport

    original = _ReplayTransport.handle_async_request

    async def record(self: Any, request: Any) -> Any:
        calls.append(str(request.url))
        return await original(self, request)

    monkeypatch.setattr(_ReplayTransport, "handle_async_request", record)
    url = f"{BASE}/buscar/?q=tv&utm_source=y"
    result = await _preview(url, {f"{BASE}/buscar/?q=tv": _ok(_html(_offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "not_a_product_link"
    assert result.store_name == "El Corte Inglés"
    assert calls == []


# 4. Strict pricing and Spanish EUR format ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12,34 €", 12.34),
        ("1.234,56 €", 1234.56),
        ("1 234,56 €", 1234.56),
        ("€ 9,99", 9.99),
        ("12,34 EUR", 12.34),
        ("EUR 12,34", 12.34),
    ],
)
def test_spanish_eur_prices_are_parsed_and_store_name_preserved(raw: str, expected: float) -> None:
    meta = HtmlMetadataExtractor.extract(_html(_offer(raw), site_name="Other"), RETAIL_URL)
    assert meta.price == expected
    assert meta.currency == "EUR"
    assert meta.store_name == "El Corte Inglés"


def test_price_without_currency_is_dropped_under_strict_pricing() -> None:
    page = (
        '<html><head><meta property="og:title" content="Auriculares">'
        '<meta property="product:price:amount" content="12.34">'
        "</head></html>"
    )
    meta = HtmlMetadataExtractor.extract(page, RETAIL_URL)
    assert meta.price is None
    assert meta.currency is None


@pytest.mark.parametrize(
    "offers",
    [
        {
            "@type": "AggregateOffer",
            "lowPrice": "10.00",
            "highPrice": "20.00",
            "priceCurrency": "EUR",
        },
        [_offer("10.00", "EUR"), _offer("15.00", "EUR")],
        _offer("12.34", None),
        _offer("12.34", "???"),
    ],
)
def test_ambiguous_or_currencyless_offers_drop_price_and_currency(offers: Any) -> None:
    meta = HtmlMetadataExtractor.extract(_html(offers), RETAIL_URL)
    assert meta.price is None
    assert meta.currency is None


# 5. Redirects, SSRF, and anti-bot --------------------------------------------


@pytest.mark.asyncio
async def test_redirect_to_same_product_with_tracking_succeeds() -> None:
    target = f"{RETAIL_URL}?utm_source=redir"
    result = await _preview(
        RETAIL_URL,
        {RETAIL_URL: (302, {"location": target}, b""), target: _ok(_html(_offer("199,99 €")))},
    )
    assert result.is_fallback is False
    assert result.price == 199.99
    assert result.currency == "EUR"
    assert result.store_name == "El Corte Inglés"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"{BASE}/",
        f"{BASE}/electronica/A99999999-otro/",
        f"{RETAIL_URL}?color=rojo",
        f"https://m.elcorteingles.es{RETAIL_PATH}",
    ],
)
async def test_redirect_off_product_or_variant_is_rejected(target: str) -> None:
    result = await _preview(
        RETAIL_URL,
        {RETAIL_URL: (302, {"location": target}, b""), target: _ok(_html(_offer()))},
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert result.price is None
    assert result.currency == DEFAULT_CURRENCY


@pytest.mark.asyncio
async def test_redirect_to_loopback_is_ssrf_blocked() -> None:
    result = await _preview(
        RETAIL_URL,
        {RETAIL_URL: (302, {"location": "http://127.0.0.1/"}, b"")},
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "ssrf_blocked"


@pytest.mark.asyncio
async def test_synthetic_antibot_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "elcorteingles_antibot.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{RETAIL_URL}?utm_source=x", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "El Corte Inglés"
    assert result.price is None
    assert result.currency == DEFAULT_CURRENCY


@pytest.mark.asyncio
async def test_200_ok_challenge_signature_degrades_to_antibot() -> None:
    challenge_html = (
        "<html><head><title>Just a moment...</title></head><body>Cloudflare</body></html>"
    )
    result = await _preview(RETAIL_URL, {RETAIL_URL: _ok(challenge_html)})
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "El Corte Inglés"


@pytest.mark.asyncio
async def test_synthetic_product_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "elcorteingles_product.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{RETAIL_URL}?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == RETAIL_URL
    assert result.title == "Auriculares inalámbricos Sony"
    assert result.price == 199.99
    assert result.currency == "EUR"
    assert result.store_name == "El Corte Inglés"
    assert result.image_url is not None


# 6. Compatibility with existing marketplaces ---------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://www.ozon.ru/product/item-123/",
        "https://www.wildberries.ru/catalog/123456/detail.aspx",
        "https://market.yandex.ru/product--test/123",
        "https://www.avito.ru/moskva/tovary/test_123",
        "https://megamarket.ru/catalog/details/test-123/",
        "https://www.amazon.es/dp/B0ABCD1234",
        "https://www.aliexpress.com/item/1005001234567890.html",
        "https://www.temu.com/es/item-g-601099512345678.html",
        "https://www.miravia.es/p/test-i1234567890-s9876543210.html",
    ],
)
def test_existing_marketplace_rules_remain_active(url: str) -> None:
    assert MarketplaceRegistry.get_rule(url) is not None
