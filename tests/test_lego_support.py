"""Offline WISHENKA-423 tests for LEGO (lego.com/es-es) link parsing and preview support.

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
PRODUCT_PATH = "/es-es/product/the-lord-of-the-rings-rivendell-10316"
OTHER_PATH = "/es-es/product/millennium-falcon-75192"
HOUSE_PATH = "/es-es/product/house-of-the-world-4-40599"
SHORT_SET_PATH = "/es-es/product/10316"
BASE = "https://www.lego.com"
PRODUCT_URL = BASE + PRODUCT_PATH
OTHER_URL = BASE + OTHER_PATH
HOUSE_URL = BASE + HOUSE_PATH
SHORT_SET_URL = BASE + SHORT_SET_PATH
HOSTS = ("lego.com", "www.lego.com")
PUBLIC_HOSTS = {
    *HOSTS,
    "shop.lego.com",
    "ideas.lego.com",
    "education.lego.com",
    "lego.build",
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
        "name": "El Señor de los Anillos: Rivendel",
        "offers": offers,
    }
    return (
        "<html><head>"
        '<meta property="og:title" content="El Señor de los Anillos: Rivendel">'
        f'<meta property="og:site_name" content="{site_name}">'
        '<meta property="og:image" content="https://plain.example/rivendell-10316.jpg">'
        '<script type="application/ld+json">' + json.dumps(data) + "</script></head></html>"
    )


def _offer(
    price: Any = "499.99",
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
    rule_cls = getattr(marketplaces, "LegoRule", None)
    assert rule_cls is not None
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, rule_cls)
    assert MarketplaceRegistry.get_rule(host) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "LEGO"
    assert derive_store_name(url) == "LEGO"


@pytest.mark.parametrize(
    "host",
    [
        "shop.lego.com",
        "ideas.lego.com",
        "education.lego.com",
        "www.www.lego.com",
        "lego.com.evil.example",
    ],
)
def test_out_of_scope_hosts_keep_generic_behavior(host: str) -> None:
    url = f"https://{host}{PRODUCT_PATH}?variant=1&utm_source=y"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{host}{PRODUCT_PATH}?variant=1"


# 2. Product URL recognition and clean_url ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            f"http://lego.com{PRODUCT_PATH}"
            "?utm_source=ig&gclid=1&fbclid=2&cmp=c&icmp=i&ef_id=e"
            "&s_kwcid=s&ref=r&src=s&from=f&q=lego&sort=asc&page=2",
            PRODUCT_URL,
        ),
        (
            f"https://www.lego.com{SHORT_SET_PATH}?utm_medium=cpc&offer_id=O1&variant=V1",
            f"{SHORT_SET_URL}?variant=V1&offer_id=O1",
        ),
        (
            f"https://lego.com{HOUSE_PATH}"
            "?colour=red&color=blue&offer=F1&sku=S1&id=I1&variant=V1#frag",
            f"{HOUSE_URL}?variant=V1&sku=S1&id=I1&offer=F1&color=blue&colour=red",
        ),
        (
            "https://lego.com/ES-ES/PRODUCT/millennium-falcon-75192?utm_source=share",
            OTHER_URL,
        ),
        (
            f"{PRODUCT_URL}/",
            PRODUCT_URL,
        ),
    ],
)
def test_clean_url_normalizes_and_retains_variant_params(raw: str, expected: str) -> None:
    clean = MarketplaceRegistry.clean_url(raw)
    assert clean == expected
    assert MarketplaceRegistry.clean_url(clean) == clean
    rule = MarketplaceRegistry.get_rule(raw)
    rule_cls = getattr(marketplaces, "LegoRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    assert rule.product_identity(raw) is not None
    assert rule.product_identity(raw) == rule.product_identity(clean)


def test_product_identity_distinguishes_products_and_variants() -> None:
    rule = MarketplaceRegistry.get_rule(PRODUCT_URL)
    rule_cls = getattr(marketplaces, "LegoRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    variant_a = f"{PRODUCT_URL}?variant=V1"
    variant_b = f"{PRODUCT_URL}?variant=V2"
    assert rule.product_identity(PRODUCT_URL) == rule.product_identity(SHORT_SET_URL)
    assert rule.product_identity(f"{PRODUCT_URL}/") == "lego:10316"
    assert rule.product_identity(PRODUCT_URL) != rule.product_identity(OTHER_URL)
    assert rule.product_identity(variant_a) != rule.product_identity(variant_b)
    assert rule.product_identity(f"{PRODUCT_URL}?variant=V1&utm_source=1") == (
        rule.product_identity(f"{PRODUCT_URL}?variant=V1&utm_source=2")
    )


def test_clean_url_logs_removed_keys_with_lego_domain(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(f"{PRODUCT_URL}?utm_source=secret&cmp=track&variant=V1")
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].url_domain == "lego"  # type: ignore[attr-defined]
    assert set(records[0].removed_keys) == {"utm_source", "cmp"}  # type: ignore[attr-defined]
    assert "secret" not in caplog.text


# 3. Non-product, out-of-region, and unsafe URLs ------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}/",
        f"{BASE}/es-es",
        f"{BASE}/es-es/categories/products",
        f"{BASE}/es-es/themes/star-wars",
        f"{BASE}/es-es/product/star-wars",
        f"{BASE}/en-us/product/millennium-falcon-75192",
        f"{BASE}/de-de/product/millennium-falcon-75192",
        f"{BASE}/fr-fr/product/millennium-falcon-75192",
        f"{BASE}/es-es/cart",
        f"{BASE}/es-es/wishlist",
        f"{BASE}/es-es/product/a/b-10316",
        f"{BASE}/es-es/product/../themes/10316",
        f"{BASE}/%2e%2e{PRODUCT_PATH}",
        f"{BASE}/es-es/product/set%00-10316",
        f"https://www.lego.com:8080{PRODUCT_PATH}",
        f"https://user:pass@www.lego.com{PRODUCT_PATH}",
    ],
)
def test_non_product_or_unsafe_urls_have_no_identity(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    rule_cls = getattr(marketplaces, "LegoRule", None)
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
    url = f"{BASE}/es-es/categories/products?utm_source=y"
    result = await _preview(url, {f"{BASE}/es-es/categories/products": _ok(_html(_offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "not_a_product_link"
    assert result.store_name == "LEGO"
    assert result.currency == DEFAULT_CURRENCY
    assert calls == []


# 4. Strict pricing and Spanish EUR format ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("499,99 €", 499.99),
        ("1.234,56 €", 1234.56),
        ("1 234,56 €", 1234.56),
        ("€ 9,99", 9.99),
        ("499,99 EUR", 499.99),
        ("EUR 499,99", 499.99),
    ],
)
def test_spanish_eur_prices_are_parsed_and_store_name_preserved(raw: str, expected: float) -> None:
    meta = HtmlMetadataExtractor.extract(_html(_offer(raw), site_name="Other"), PRODUCT_URL)
    assert meta.price == expected
    assert meta.currency == "EUR"
    assert meta.store_name == "LEGO"


def test_price_without_currency_is_dropped_under_strict_pricing() -> None:
    page = (
        '<html><head><meta property="og:title" content="El Señor de los Anillos: Rivendel">'
        '<meta property="product:price:amount" content="499.99">'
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
            "lowPrice": "399.99",
            "highPrice": "499.99",
            "priceCurrency": "EUR",
        },
        [_offer("399.99", "EUR"), _offer("499.99", "EUR")],
        _offer("$499.99", None),
        _offer("499.99", None),
        _offer("499.99", "???"),
    ],
)
def test_ambiguous_or_currencyless_offers_drop_price_and_currency(offers: Any) -> None:
    meta = HtmlMetadataExtractor.extract(_html(offers), PRODUCT_URL)
    assert meta.price is None
    assert meta.currency is None


# 5. Redirects, SSRF, and anti-bot --------------------------------------------


@pytest.mark.asyncio
async def test_redirect_from_short_link_to_product_succeeds() -> None:
    short_url = "https://lego.build/rivendell"
    result = await _preview(
        short_url,
        {
            short_url: (302, {"location": PRODUCT_URL}, b""),
            PRODUCT_URL: _ok(_html(_offer("499,99 €"))),
        },
    )
    assert result.is_fallback is False
    assert result.price == 499.99
    assert result.currency == "EUR"
    assert result.store_name == "LEGO"


@pytest.mark.asyncio
async def test_redirect_to_same_product_with_tracking_succeeds() -> None:
    target = f"{PRODUCT_URL}?utm_source=redir&cmp=999"
    result = await _preview(
        PRODUCT_URL,
        {PRODUCT_URL: (302, {"location": target}, b""), target: _ok(_html(_offer("499,99 €")))},
    )
    assert result.is_fallback is False
    assert result.price == 499.99
    assert result.currency == "EUR"
    assert result.store_name == "LEGO"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"{BASE}/",
        f"{BASE}/es-es/categories/products",
        OTHER_URL,
        f"{PRODUCT_URL}?variant=V1",
        f"https://shop.lego.com{PRODUCT_PATH}",
        f"{BASE}/en-us/product/the-lord-of-the-rings-rivendell-10316",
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
    cassette = Cassette.load(CASSETTES_DIR / "lego_antibot.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=x", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "LEGO"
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
    assert result.store_name == "LEGO"


@pytest.mark.asyncio
async def test_synthetic_product_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "lego_product.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == PRODUCT_URL
    assert result.title == "El Señor de los Anillos: Rivendel"
    assert result.price == 499.99
    assert result.currency == "EUR"
    assert result.store_name == "LEGO"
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
        "https://www.ikea.com/es/es/p/billy-libreria-blanco-00263850/",
        "https://www.zara.com/es/es/camisa-lino-p01234567.html",
        "https://www.zalando.es/nike-sportswear-air-max-sneakers-bajos-ni112o0bt-a11.html",
    ],
)
def test_existing_marketplace_rules_remain_active(url: str) -> None:
    assert MarketplaceRegistry.get_rule(url) is not None
