"""Offline WISHENKA-425 tests for Carrefour (carrefour.es) link parsing and preview support.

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
PRODUCT_1P_PATH = "/supermercado/aceite-de-oliva-virgen-extra-carbonell-1-l/R-521004268/p"
PRODUCT_3P_PATH = "/bodega/aperol-licores/R-VC4AECOMM-432352b/p"
PRODUCT_VC4A_PATH = "/electrodomesticos/lavadora-bosch/VC4A-987654/p"
PRODUCT_NUM_PATH = "/supermercado/producto-ejemplo/521004268/p"

BASE = "https://www.carrefour.es"
PRODUCT_1P_URL = BASE + PRODUCT_1P_PATH
PRODUCT_3P_URL = BASE + PRODUCT_3P_PATH
PRODUCT_VC4A_URL = BASE + PRODUCT_VC4A_PATH
PRODUCT_NUM_URL = BASE + PRODUCT_NUM_PATH

HOSTS = ("carrefour.es", "www.carrefour.es")
PUBLIC_HOSTS = {
    *HOSTS,
    "viajes.carrefour.es",
    "pass.carrefour.es",
    "serviciosfinancieros.carrefour.es",
    "short.example",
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


def _html(offers: Any, *, site_name: str = "Bodega Directa SL") -> str:
    data = {
        "@type": "Product",
        "name": "Aceite de oliva virgen extra Carbonell 1 l",
        "offers": offers,
    }
    return (
        "<html><head>"
        '<meta property="og:title" content="Aceite de oliva virgen extra Carbonell 1 l">'
        f'<meta property="og:site_name" content="{site_name}">'
        '<meta property="og:image" content="https://plain.example/carrefour-1p.jpg">'
        '<script type="application/ld+json">' + json.dumps(data) + "</script></head></html>"
    )


def _offer(
    price: Any = "9,49",
    currency: str | None = "EUR",
    url: str | None = PRODUCT_1P_URL,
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
    url = f"https://{host}{PRODUCT_1P_PATH}"
    rule_cls = getattr(marketplaces, "CarrefourRule", None)
    assert rule_cls is not None
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, rule_cls)
    assert MarketplaceRegistry.get_rule(host) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "Carrefour"
    assert derive_store_name(url) == "Carrefour"


@pytest.mark.parametrize(
    "host",
    [
        "viajes.carrefour.es",
        "pass.carrefour.es",
        "serviciosfinancieros.carrefour.es",
        "www.www.carrefour.es",
        "carrefour.es.evil.example",
    ],
)
def test_out_of_scope_hosts_keep_generic_behavior(host: str) -> None:
    url = f"https://{host}{PRODUCT_1P_PATH}?offer=123&utm_source=y"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{host}{PRODUCT_1P_PATH}?offer=123"


# 2. Product URL recognition and clean_url ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            f"http://carrefour.es{PRODUCT_1P_PATH}"
            "?utm_source=ig&gclid=1&fbclid=2&msclkid=3&ic_source=s"
            "&ic_medium=m&ic_campaign=c&ref=r&src=s&q=aceite&sort=asc&page=2#top",
            PRODUCT_1P_URL,
        ),
        (
            f"https://www.carrefour.es{PRODUCT_3P_PATH}?utm_medium=cpc",
            PRODUCT_3P_URL,
        ),
        (
            f"https://carrefour.es{PRODUCT_VC4A_PATH}?utm_campaign=spring",
            PRODUCT_VC4A_URL,
        ),
        (
            f"https://carrefour.es{PRODUCT_NUM_PATH}?ref=home",
            PRODUCT_NUM_URL,
        ),
        (
            f"{PRODUCT_1P_URL}/",
            PRODUCT_1P_URL,
        ),
        (
            f"{PRODUCT_1P_URL[:-2]}/P?utm_source=share",
            PRODUCT_1P_URL,
        ),
        (
            f"{PRODUCT_3P_URL}?capacity=70cl&talla=m&size=l&colour=red&color=blue"
            "&sku_id=s2&sku=s1&variant=v1&seller_id=sl2&seller=sl1"
            "&offer_id=o2&offer=o1&utm_source=x#frag",
            f"{PRODUCT_3P_URL}?offer=o1&offer_id=o2&seller=sl1&seller_id=sl2"
            "&variant=v1&sku=s1&sku_id=s2&color=blue&colour=red"
            "&size=l&talla=m&capacity=70cl",
        ),
        (
            f"{PRODUCT_3P_URL}?offer=123&offer=456&seller=abc",
            f"{PRODUCT_3P_URL}?offer=123&seller=abc",
        ),
    ],
)
def test_clean_url_normalizes_and_retains_variant_params(raw: str, expected: str) -> None:
    clean = MarketplaceRegistry.clean_url(raw)
    assert clean == expected
    assert MarketplaceRegistry.clean_url(clean) == clean
    rule = MarketplaceRegistry.get_rule(raw)
    rule_cls = getattr(marketplaces, "CarrefourRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    assert rule.product_identity(raw) is not None
    assert rule.product_identity(raw) == rule.product_identity(clean)


def test_product_identity_distinguishes_products_and_variants() -> None:
    rule = MarketplaceRegistry.get_rule(PRODUCT_1P_URL)
    rule_cls = getattr(marketplaces, "CarrefourRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    assert rule.product_identity(PRODUCT_1P_URL) == "carrefour:r-521004268"
    assert rule.product_identity(f"{PRODUCT_1P_URL}/") == "carrefour:r-521004268"
    assert rule.product_identity(PRODUCT_3P_URL) == "carrefour:r-vc4aecomm-432352b"
    assert rule.product_identity(PRODUCT_VC4A_URL) == "carrefour:vc4a-987654"
    assert rule.product_identity(PRODUCT_NUM_URL) == "carrefour:521004268"
    assert rule.product_identity(PRODUCT_1P_URL) != rule.product_identity(PRODUCT_3P_URL)
    assert rule.product_identity(f"{PRODUCT_3P_URL}?offer=123") == (
        "carrefour:r-vc4aecomm-432352b?offer=123"
    )
    assert rule.product_identity(f"{PRODUCT_3P_URL}?offer=123") != (
        rule.product_identity(f"{PRODUCT_3P_URL}?offer=456")
    )
    assert rule.product_identity(f"{PRODUCT_3P_URL}?offer=123&utm_source=1") == (
        rule.product_identity(f"{PRODUCT_3P_URL}?offer=123&utm_source=2")
    )


def test_clean_url_logs_removed_keys_with_carrefour_domain(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(
            f"{PRODUCT_1P_URL}?utm_source=secret&ic_campaign=track&offer=123"
        )
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].url_domain == "carrefour"  # type: ignore[attr-defined]
    removed = set(records[0].removed_keys)  # type: ignore[attr-defined]
    assert removed == {"utm_source", "ic_campaign"}
    assert "secret" not in caplog.text


# 3. Non-product and unsafe URLs ----------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}/",
        f"{BASE}/supermercado",
        f"{BASE}/electrodomesticos",
        f"{BASE}/bodega",
        f"{BASE}/ofertas",
        f"{BASE}/folletos",
        f"{BASE}/p",
        f"{BASE}/electrodomesticos/p",
        f"{BASE}/supermercado/aceite/p",
        f"{BASE}/carrito",
        f"{BASE}/carrito/item/R-12345/p",
        f"{BASE}/checkout/R-12345/p",
        f"{BASE}/mi-cuenta/R-12345/p",
        f"{BASE}/login",
        f"{BASE}/registro",
        f"{BASE}/buscar",
        f"{BASE}/tiendas",
        f"{BASE}/club-carrefour",
        f"{BASE}/supermercado/aceite/notanid/p",
        f"{BASE}/supermercado/../carrito/R-12345/p",
        f"{BASE}/%2e%2e{PRODUCT_1P_PATH}",
        f"{BASE}/supermercado/aceite/R-521004268%00/p",
        f"https://www.carrefour.es:8080{PRODUCT_1P_PATH}",
        f"https://user:pass@www.carrefour.es{PRODUCT_1P_PATH}",
    ],
)
def test_non_product_or_unsafe_urls_have_no_identity(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    rule_cls = getattr(marketplaces, "CarrefourRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    assert rule.product_identity(url) is None


@pytest.mark.asyncio
async def test_non_product_url_degrades_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    from wishenka.items.fetcher import _ReplayTransport

    original = _ReplayTransport.handle_async_request

    async def record(self: Any, request: Any) -> Any:
        calls.append(str(request.url))
        return await original(self, request)

    monkeypatch.setattr(_ReplayTransport, "handle_async_request", record)
    url = f"{BASE}/supermercado?utm_source=y"
    result = await _preview(url, {f"{BASE}/supermercado": _ok(_html(_offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "not_a_product_link"
    assert result.store_name == "Carrefour"
    assert result.currency == DEFAULT_CURRENCY
    assert calls == []


# 4. Strict pricing and Spanish EUR format ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("29,99 €", 29.99),
        ("1.299,00 €", 1299.0),
        ("1 299,00 €", 1299.0),
        ("€ 29,99", 29.99),
        ("29,99 EUR", 29.99),
        ("EUR 29,99", 29.99),
    ],
)
def test_spanish_eur_prices_are_parsed_and_store_name_preserved(raw: str, expected: float) -> None:
    meta = HtmlMetadataExtractor.extract(
        _html(_offer(raw), site_name="Bodega Directa SL"), PRODUCT_1P_URL
    )
    assert meta.price == expected
    assert meta.currency == "EUR"
    assert meta.store_name == "Carrefour"


def test_price_without_currency_is_dropped_under_strict_pricing() -> None:
    page = (
        '<html><head><meta property="og:title" content="Aceite Carbonell 1 l">'
        '<meta property="product:price:amount" content="9.49">'
        "</head></html>"
    )
    meta = HtmlMetadataExtractor.extract(page, PRODUCT_1P_URL)
    assert meta.price is None
    assert meta.currency is None


@pytest.mark.parametrize(
    "offers",
    [
        {
            "@type": "AggregateOffer",
            "lowPrice": "9.49",
            "highPrice": "12.99",
            "priceCurrency": "EUR",
        },
        [_offer("9.49", "EUR"), _offer("12.99", "EUR")],
        _offer("$29.99", None),
        _offer("29.99", None),
        _offer("29.99", "???"),
    ],
)
def test_ambiguous_or_currencyless_offers_drop_price_and_currency(offers: Any) -> None:
    meta = HtmlMetadataExtractor.extract(_html(offers), PRODUCT_1P_URL)
    assert meta.price is None
    assert meta.currency is None


# 5. 1P/3P cassettes, redirects, SSRF, and anti-bot ---------------------------


@pytest.mark.asyncio
async def test_synthetic_product_1p_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "carrefour_product_1p.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_1P_URL}?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == PRODUCT_1P_URL
    assert result.title == "Aceite de oliva virgen extra Carbonell 1 l"
    assert result.price == 9.49
    assert result.currency == "EUR"
    assert result.store_name == "Carrefour"
    assert result.image_url is not None


@pytest.mark.asyncio
async def test_synthetic_product_3p_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "carrefour_product_3p.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_3P_URL}?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == PRODUCT_3P_URL
    assert result.title == "Aperol Aperitivo 70 cl"
    assert result.price == 14.95
    assert result.currency == "EUR"
    assert result.store_name == "Carrefour"
    assert result.image_url is not None


@pytest.mark.asyncio
async def test_redirect_from_short_link_to_product_succeeds() -> None:
    short_url = "https://short.example/carrefour-oil"
    result = await _preview(
        short_url,
        {
            short_url: (302, {"location": PRODUCT_1P_URL}, b""),
            PRODUCT_1P_URL: _ok(_html(_offer("9,49 €"))),
        },
    )
    assert result.is_fallback is False
    assert result.price == 9.49
    assert result.currency == "EUR"
    assert result.store_name == "Carrefour"


@pytest.mark.asyncio
async def test_redirect_to_same_product_with_tracking_succeeds() -> None:
    target = f"{PRODUCT_1P_URL}?utm_source=redir&ic_campaign=999"
    result = await _preview(
        PRODUCT_1P_URL,
        {
            PRODUCT_1P_URL: (302, {"location": target}, b""),
            target: _ok(_html(_offer("9,49 €"))),
        },
    )
    assert result.is_fallback is False
    assert result.price == 9.49
    assert result.currency == "EUR"
    assert result.store_name == "Carrefour"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"{BASE}/",
        f"{BASE}/supermercado",
        PRODUCT_3P_URL,
        f"{PRODUCT_1P_URL}?offer=999",
        f"https://viajes.carrefour.es{PRODUCT_1P_PATH}",
    ],
)
async def test_redirect_off_product_or_variant_is_rejected(target: str) -> None:
    result = await _preview(
        PRODUCT_1P_URL,
        {PRODUCT_1P_URL: (302, {"location": target}, b""), target: _ok(_html(_offer()))},
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert result.price is None
    assert result.currency == DEFAULT_CURRENCY


@pytest.mark.asyncio
async def test_redirect_to_loopback_is_ssrf_blocked() -> None:
    result = await _preview(
        PRODUCT_1P_URL,
        {PRODUCT_1P_URL: (302, {"location": "http://127.0.0.1/"}, b"")},
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "ssrf_blocked"


@pytest.mark.asyncio
async def test_synthetic_antibot_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "carrefour_antibot.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_1P_URL}?utm_source=x", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "Carrefour"
    assert result.price is None
    assert result.currency == DEFAULT_CURRENCY


@pytest.mark.asyncio
async def test_200_ok_challenge_signature_degrades_to_antibot() -> None:
    challenge_html = (
        "<html><head><title>Just a moment...</title></head><body>Cloudflare</body></html>"
    )
    result = await _preview(PRODUCT_1P_URL, {PRODUCT_1P_URL: _ok(challenge_html)})
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "Carrefour"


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
        "https://www.ikea.com/es/es/p/billy-libreria-blanco-00263850/",
        "https://www.zara.com/es/es/camisa-lino-p01234567.html",
        "https://www.zalando.es/nike-sportswear-air-max-sneakers-bajos-ni112o0bt-a11.html",
        "https://www.lego.com/es-es/product/the-lord-of-the-rings-rivendell-10316",
        "https://www.apple.com/es/shop/product/MTJV3ZM/A/airpods-pro-2",
    ],
)
def test_existing_marketplace_rules_remain_active(url: str) -> None:
    assert MarketplaceRegistry.get_rule(url) is not None
