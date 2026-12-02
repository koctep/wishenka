"""Offline WISHENKA-418 tests for IKEA (ikea.com/es/es) link parsing and preview support.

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
PRODUCT_PATH = "/es/es/p/billy-libreria-blanco-00263850/"
PRODUCT_PATH_NO_SLASH = "/es/es/p/billy-libreria-blanco-00263850"
COMBO_PATH = "/es/es/p/pax-armario-blanco-s89485672/"
BASE = "https://www.ikea.com"
PRODUCT_URL = BASE + PRODUCT_PATH
COMBO_URL = BASE + COMBO_PATH
HOSTS = ("ikea.com", "www.ikea.com")
PUBLIC_HOSTS = {
    *HOSTS,
    "m.ikea.com",
    "ww8.ikea.com",
    "ikea.fr",
    "ikea.de",
    "ingka.page.link",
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
    data = {
        "@type": "Product",
        "name": "BILLY Librería, blanco, 80x28x202 cm",
        "offers": offers,
    }
    return (
        '<html><head><meta property="og:title" '
        'content="BILLY Librería, blanco, 80x28x202 cm">'
        f'<meta property="og:site_name" content="{site_name}">'
        '<meta property="og:image" content="https://plain.example/billy.jpg">'
        '<script type="application/ld+json">' + json.dumps(data) + "</script></head></html>"
    )


def _offer(
    price: Any = "59.99",
    currency: str | None = "EUR",
    url: str | None = PRODUCT_URL,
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
    url = f"https://{host}{PRODUCT_PATH}"
    rule_cls = getattr(marketplaces, "IkeaRule", None)
    assert rule_cls is not None
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, rule_cls)
    assert MarketplaceRegistry.get_rule(host) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "IKEA"
    assert derive_store_name(url) == "IKEA"


@pytest.mark.parametrize(
    "host",
    [
        "m.ikea.com",
        "ww8.ikea.com",
        "ikea.fr",
        "ikea.de",
        "www.www.ikea.com",
        "ikea.com.evil.example",
    ],
)
def test_out_of_scope_hosts_keep_generic_behavior(host: str) -> None:
    url = f"https://{host}{PRODUCT_PATH}?variant=white&utm_source=y"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{host}{PRODUCT_PATH}?variant=white"


# 2. Product URL recognition and clean_url ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            f"http://ikea.com{PRODUCT_PATH_NO_SLASH}"
            "?utm_source=ig&gclid=1&fbclid=2&ref=r&src=s&from=f"
            "&q=billy&query=estanteria&sort=asc&page=2",
            PRODUCT_URL,
        ),
        (
            f"https://www.ikea.com{COMBO_PATH}?utm_medium=cpc&color=blanco&variant=200",
            f"{COMBO_URL}?variant=200&color=blanco",
        ),
        (
            f"https://ikea.com{PRODUCT_PATH}"
            "?gclid=123&id=42&offer_id=O2&offer=O1&article=A1&sku_id=K2&sku=K1",
            f"{PRODUCT_URL}?sku=K1&sku_id=K2&article=A1&offer=O1&offer_id=O2&id=42",
        ),
        (
            f"https://www.ikea.com{PRODUCT_PATH_NO_SLASH}?talla=M&size=L&colour=white&modal=1#frag",
            f"{PRODUCT_URL}?colour=white&size=L&talla=M",
        ),
    ],
)
def test_clean_url_normalizes_and_retains_variant_params(raw: str, expected: str) -> None:
    clean = MarketplaceRegistry.clean_url(raw)
    assert clean == expected
    assert MarketplaceRegistry.clean_url(clean) == clean
    rule = MarketplaceRegistry.get_rule(raw)
    rule_cls = getattr(marketplaces, "IkeaRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    assert rule.product_identity(raw) is not None
    assert rule.product_identity(raw) == rule.product_identity(clean)


def test_product_identity_distinguishes_products_and_variants() -> None:
    rule = MarketplaceRegistry.get_rule(PRODUCT_URL)
    rule_cls = getattr(marketplaces, "IkeaRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    variant_a = f"{PRODUCT_URL}?variant=blanco"
    variant_b = f"{PRODUCT_URL}?variant=roble"
    assert rule.product_identity(PRODUCT_URL) != rule.product_identity(COMBO_URL)
    assert rule.product_identity(variant_a) != rule.product_identity(variant_b)


def test_clean_url_logs_removed_keys_with_ikea_domain(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(f"{PRODUCT_URL}?utm_source=secret&q=billy&variant=blanco")
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].url_domain == "ikea"  # type: ignore[attr-defined]
    assert set(records[0].removed_keys) == {"utm_source", "q"}  # type: ignore[attr-defined]
    assert "secret" not in caplog.text


# 3. Non-product, out-of-region, and unsafe URLs ------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}/",
        f"{BASE}/es/es/",
        f"{BASE}/es/es/cat/estanterias",
        f"{BASE}/es/es/search/?q=billy",
        f"{BASE}/es/es/shoppingcart/",
        f"{BASE}/es/es/favourites/",
        f"{BASE}/es/es/customer-service/",
        f"{BASE}/fr/fr/p/billy-libreria-blanco-00263850/",
        f"{BASE}/us/en/p/billy-libreria-blanco-00263850/",
        f"{BASE}/es/en/p/billy-libreria-blanco-00263850/",
        f"{BASE}/es/es/p/solo-slug/",
        f"{BASE}/es/es/p/billy/../otro-00263850/",
        f"{BASE}/%2e%2e{PRODUCT_PATH}",
        f"{BASE}/es/es/p/billy%00-00263850/",
        f"https://www.ikea.com:8080{PRODUCT_PATH}",
        f"https://user:pass@www.ikea.com{PRODUCT_PATH}",
    ],
)
def test_non_product_or_unsafe_urls_have_no_identity(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    rule_cls = getattr(marketplaces, "IkeaRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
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
    url = f"{BASE}/es/es/search/?q=billy&utm_source=y"
    result = await _preview(url, {f"{BASE}/es/es/search/": _ok(_html(_offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "not_a_product_link"
    assert result.store_name == "IKEA"
    assert result.currency == DEFAULT_CURRENCY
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
    meta = HtmlMetadataExtractor.extract(_html(_offer(raw), site_name="Other"), PRODUCT_URL)
    assert meta.price == expected
    assert meta.currency == "EUR"
    assert meta.store_name == "IKEA"


def test_price_without_currency_is_dropped_under_strict_pricing() -> None:
    page = (
        '<html><head><meta property="og:title" content="BILLY Librería">'
        '<meta property="product:price:amount" content="12.34">'
        "</head></html>"
    )
    meta = HtmlMetadataExtractor.extract(page, PRODUCT_URL)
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
        _offer("$12.34", None),
        _offer("12.34", None),
        _offer("12.34", "???"),
    ],
)
def test_ambiguous_or_currencyless_offers_drop_price_and_currency(offers: Any) -> None:
    meta = HtmlMetadataExtractor.extract(_html(offers), PRODUCT_URL)
    assert meta.price is None
    assert meta.currency is None


# 5. Redirects, SSRF, and anti-bot --------------------------------------------


@pytest.mark.asyncio
async def test_redirect_from_short_link_to_product_succeeds() -> None:
    short_url = "https://ingka.page.link/abc123"
    result = await _preview(
        short_url,
        {
            short_url: (302, {"location": PRODUCT_URL}, b""),
            PRODUCT_URL: _ok(_html(_offer("59,99 €"))),
        },
    )
    assert result.is_fallback is False
    assert result.price == 59.99
    assert result.currency == "EUR"
    assert result.store_name == "IKEA"


@pytest.mark.asyncio
async def test_redirect_to_same_product_with_tracking_succeeds() -> None:
    target = f"{PRODUCT_URL}?utm_source=redir"
    result = await _preview(
        PRODUCT_URL,
        {PRODUCT_URL: (302, {"location": target}, b""), target: _ok(_html(_offer("59,99 €")))},
    )
    assert result.is_fallback is False
    assert result.price == 59.99
    assert result.currency == "EUR"
    assert result.store_name == "IKEA"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"{BASE}/es/es/",
        f"{BASE}/es/es/cat/estanterias",
        COMBO_URL,
        f"{PRODUCT_URL}?variant=roble",
        f"{BASE}/fr/fr/p/billy-libreria-blanco-00263850/",
        f"https://m.ikea.com{PRODUCT_PATH}",
    ],
)
async def test_redirect_off_product_or_variant_is_rejected(target: str) -> None:
    result = await _preview(
        PRODUCT_URL,
        {PRODUCT_URL: (302, {"location": target}, b""), target: _ok(_html(_offer()))},
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert result.price is None
    assert result.currency == DEFAULT_CURRENCY


@pytest.mark.asyncio
async def test_redirect_to_loopback_is_ssrf_blocked() -> None:
    result = await _preview(
        PRODUCT_URL,
        {PRODUCT_URL: (302, {"location": "http://127.0.0.1/"}, b"")},
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "ssrf_blocked"


@pytest.mark.asyncio
async def test_synthetic_antibot_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "ikea_antibot.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=x", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "IKEA"
    assert result.price is None
    assert result.currency == DEFAULT_CURRENCY


@pytest.mark.asyncio
async def test_200_ok_challenge_signature_degrades_to_antibot() -> None:
    challenge_html = (
        "<html><head><title>Just a moment...</title></head><body>Cloudflare</body></html>"
    )
    result = await _preview(PRODUCT_URL, {PRODUCT_URL: _ok(challenge_html)})
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "IKEA"


@pytest.mark.asyncio
async def test_synthetic_product_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "ikea_product.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == PRODUCT_URL
    assert result.title == "BILLY Librería, blanco, 80x28x202 cm"
    assert result.price == 59.99
    assert result.currency == "EUR"
    assert result.store_name == "IKEA"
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
        "https://www.elcorteingles.es/electronica/A54773733-auriculares/",
        "https://www.pccomponentes.com/portatil-alurin-flex-advance-amd-ryzen-5-7430",
        "https://www.mediamarkt.es/es/product/_ok-owm-6143-d-6-kg-169976364.html",
        "https://www.decathlon.es/es/p/tienda-campana-trekking-mt900/_/R-p-301558",
    ],
)
def test_existing_marketplace_rules_remain_active(url: str) -> None:
    assert MarketplaceRegistry.get_rule(url) is not None
