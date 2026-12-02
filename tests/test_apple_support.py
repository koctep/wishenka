"""Offline WISHENKA-424 tests for Apple (apple.com/es) link parsing and preview support.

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
PRODUCT_PATH = "/es/shop/product/MTJV3ZM/A/airpods-pro-2"
PRODUCT_PART_REV_PATH = "/es/shop/product/MTJV3ZM/A"
PRODUCT_SINGLE_SLUG_PATH = "/es/shop/product/MX532ZM/airtag"
PRODUCT_SINGLE_PATH = "/es/shop/product/MX532ZM"
BUY_PATH = "/es/shop/buy-iphone/iphone-16-pro"
BUY_CONFIG_PATH = "/es/shop/buy-iphone/iphone-16-pro/256gb-titanio-desierto"
BUY_MAC_PATH = "/es/shop/buy-mac/macbook-air/13-pulgadas-m3-16gb-512gb"

BASE = "https://www.apple.com"
PRODUCT_URL = BASE + PRODUCT_PATH
PRODUCT_PART_REV_URL = BASE + PRODUCT_PART_REV_PATH
PRODUCT_SINGLE_SLUG_URL = BASE + PRODUCT_SINGLE_SLUG_PATH
PRODUCT_SINGLE_URL = BASE + PRODUCT_SINGLE_PATH
BUY_URL = BASE + BUY_PATH
BUY_CONFIG_URL = BASE + BUY_CONFIG_PATH
BUY_MAC_URL = BASE + BUY_MAC_PATH

HOSTS = ("apple.com", "www.apple.com")
PUBLIC_HOSTS = {
    *HOSTS,
    "store.apple.com",
    "apps.apple.com",
    "support.apple.com",
    "developer.apple.com",
    "apple.co",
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
        "name": "AirPods Pro (2.ª generación) con estuche MagSafe (USB-C)",
        "offers": offers,
    }
    return (
        "<html><head>"
        '<meta property="og:title" content="AirPods Pro (2.ª generación)">'
        f'<meta property="og:site_name" content="{site_name}">'
        '<meta property="og:image" content="https://plain.example/airpods-pro-2.jpg">'
        '<script type="application/ld+json">' + json.dumps(data) + "</script></head></html>"
    )


def _offer(
    price: Any = "279.00",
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
    rule_cls = getattr(marketplaces, "AppleRule", None)
    assert rule_cls is not None
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, rule_cls)
    assert MarketplaceRegistry.get_rule(host) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "Apple"
    assert derive_store_name(url) == "Apple"


@pytest.mark.parametrize(
    "host",
    [
        "store.apple.com",
        "apps.apple.com",
        "support.apple.com",
        "developer.apple.com",
        "www.www.apple.com",
        "apple.com.evil.example",
    ],
)
def test_out_of_scope_hosts_keep_generic_behavior(host: str) -> None:
    url = f"https://{host}{PRODUCT_PATH}?storage=256gb&utm_source=y"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{host}{PRODUCT_PATH}?storage=256gb"


# 2. Product URL recognition and clean_url ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            f"http://apple.com{PRODUCT_PATH}"
            "?utm_source=ig&gclid=1&fbclid=2&cid=c&aosid=a&afid=f"
            "&ref=r&src=s&from=fr&q=airpods&sort=asc&page=2#top",
            PRODUCT_URL,
        ),
        (
            f"https://www.apple.com{PRODUCT_PART_REV_PATH}?utm_medium=cpc",
            PRODUCT_PART_REV_URL,
        ),
        (
            f"https://apple.com{PRODUCT_SINGLE_SLUG_PATH}?utm_campaign=spring",
            PRODUCT_SINGLE_SLUG_URL,
        ),
        (
            f"https://apple.com{PRODUCT_SINGLE_PATH}?cid=123",
            PRODUCT_SINGLE_URL,
        ),
        (
            "https://apple.com/ES/SHOP/PRODUCT/MTJV3ZM/A/airpods-pro-2?utm_source=share",
            PRODUCT_URL,
        ),
        (
            f"{PRODUCT_URL}/",
            PRODUCT_URL,
        ),
        (
            f"http://apple.com{BUY_PATH}?utm_source=mail#section",
            BUY_URL,
        ),
        (
            "https://apple.com/ES/SHOP/BUY-IPHONE/iphone-16-pro?cid=99",
            BUY_URL,
        ),
        (
            f"https://www.apple.com{BUY_CONFIG_PATH}/?utm_source=ig",
            BUY_CONFIG_URL,
        ),
        (
            f"https://apple.com{BUY_MAC_PATH}?ref=home",
            BUY_MAC_URL,
        ),
        (
            f"{BUY_URL}?band=mil&case=ti&connectivity=5g&size=46mm&memory=16gb"
            "&capacity=512gb&storage=256gb&finish=nat&colour=blk&color=des"
            "&model=pro&variant=v1&sku=s1&part=p1&option=o1&step=fin&product=p0"
            "&utm_source=x#frag",
            f"{BUY_URL}?product=p0&step=fin&option=o1&part=p1&sku=s1&variant=v1"
            "&model=pro&color=des&colour=blk&finish=nat&storage=256gb"
            "&capacity=512gb&memory=16gb&size=46mm&connectivity=5g&case=ti&band=mil",
        ),
        (
            f"{BUY_URL}?color=desert&color=black&storage=256gb",
            f"{BUY_URL}?color=desert&storage=256gb",
        ),
    ],
)
def test_clean_url_normalizes_and_retains_variant_params(raw: str, expected: str) -> None:
    clean = MarketplaceRegistry.clean_url(raw)
    assert clean == expected
    assert MarketplaceRegistry.clean_url(clean) == clean
    rule = MarketplaceRegistry.get_rule(raw)
    rule_cls = getattr(marketplaces, "AppleRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    assert rule.product_identity(raw) is not None
    assert rule.product_identity(raw) == rule.product_identity(clean)


def test_product_identity_distinguishes_products_and_variants() -> None:
    rule = MarketplaceRegistry.get_rule(PRODUCT_URL)
    rule_cls = getattr(marketplaces, "AppleRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    assert rule.product_identity(PRODUCT_URL) == "apple:product:mtjv3zm/a"
    assert rule.product_identity(PRODUCT_URL) == rule.product_identity(PRODUCT_PART_REV_URL)
    assert rule.product_identity(f"{PRODUCT_URL}/") == "apple:product:mtjv3zm/a"
    assert rule.product_identity(PRODUCT_SINGLE_SLUG_URL) == "apple:product:mx532zm"
    assert rule.product_identity(PRODUCT_SINGLE_SLUG_URL) == (
        rule.product_identity(PRODUCT_SINGLE_URL)
    )
    assert rule.product_identity(BUY_URL) == "apple:buy-iphone:iphone-16-pro"
    assert rule.product_identity(BUY_CONFIG_URL) == (
        "apple:buy-iphone:iphone-16-pro/256gb-titanio-desierto"
    )
    assert rule.product_identity(BUY_URL) != rule.product_identity(BUY_CONFIG_URL)
    assert rule.product_identity(PRODUCT_URL) != rule.product_identity(PRODUCT_SINGLE_URL)
    assert rule.product_identity(f"{BUY_URL}?storage=256gb") != (
        rule.product_identity(f"{BUY_URL}?storage=512gb")
    )
    assert rule.product_identity(f"{BUY_URL}?storage=256gb&utm_source=1") == (
        rule.product_identity(f"{BUY_URL}?storage=256gb&utm_source=2")
    )


def test_clean_url_logs_removed_keys_with_apple_domain(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(f"{PRODUCT_URL}?utm_source=secret&cid=track&color=white")
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].url_domain == "apple"  # type: ignore[attr-defined]
    assert set(records[0].removed_keys) == {"utm_source", "cid"}  # type: ignore[attr-defined]
    assert "secret" not in caplog.text


# 3. Non-product, out-of-region, and unsafe URLs ------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}/",
        f"{BASE}/es",
        f"{BASE}/es/shop",
        f"{BASE}/es/iphone",
        f"{BASE}/es/mac",
        f"{BASE}/es/shop/buy-iphone",
        f"{BASE}/es/shop/buy-mac",
        f"{BASE}/es/shop/buy-ipad",
        f"{BASE}/es/shop/buy-watch",
        f"{BASE}/es/shop/product",
        f"{BASE}/es/shop/product/airpods",
        f"{BASE}/es/shop/bag",
        f"{BASE}/es/shop/checkout",
        f"{BASE}/es/shop/account/home",
        f"{BASE}/es/shop/saved-items",
        f"{BASE}/es/shop/accessories/all-accessories",
        f"{BASE}/es/shop/gifts",
        f"{BASE}/shop/product/MTJV3ZM/A",
        f"{BASE}/us/shop/product/MTJV3ZM/A",
        f"{BASE}/uk/shop/buy-iphone/iphone-16-pro",
        f"{BASE}{PRODUCT_PATH}/extra",
        f"{BASE}{BUY_CONFIG_PATH}/extra",
        f"{BASE}/es/shop/product/../bag",
        f"{BASE}/%2e%2e{PRODUCT_PATH}",
        f"{BASE}/es/shop/product/MTJV3ZM%00/A",
        f"https://www.apple.com:8080{PRODUCT_PATH}",
        f"https://user:pass@www.apple.com{PRODUCT_PATH}",
    ],
)
def test_non_product_or_unsafe_urls_have_no_identity(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    rule_cls = getattr(marketplaces, "AppleRule", None)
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
    url = f"{BASE}/es/shop/buy-iphone?utm_source=y"
    result = await _preview(url, {f"{BASE}/es/shop/buy-iphone": _ok(_html(_offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "not_a_product_link"
    assert result.store_name == "Apple"
    assert result.currency == DEFAULT_CURRENCY
    assert calls == []


# 4. Strict pricing and Spanish EUR format ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("279,00 €", 279.0),
        ("1.219,00 €", 1219.0),
        ("1 219,00 €", 1219.0),
        ("€ 279,00", 279.0),
        ("279,00 EUR", 279.0),
        ("EUR 279,00", 279.0),
    ],
)
def test_spanish_eur_prices_are_parsed_and_store_name_preserved(raw: str, expected: float) -> None:
    meta = HtmlMetadataExtractor.extract(_html(_offer(raw), site_name="Other"), PRODUCT_URL)
    assert meta.price == expected
    assert meta.currency == "EUR"
    assert meta.store_name == "Apple"


def test_price_without_currency_is_dropped_under_strict_pricing() -> None:
    page = (
        '<html><head><meta property="og:title" content="AirPods Pro (2.ª generación)">'
        '<meta property="product:price:amount" content="279.00">'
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
            "lowPrice": "249.00",
            "highPrice": "279.00",
            "priceCurrency": "EUR",
        },
        [_offer("249.00", "EUR"), _offer("279.00", "EUR")],
        _offer("$279.00", None),
        _offer("279.00", None),
        _offer("279.00", "???"),
    ],
)
def test_ambiguous_or_currencyless_offers_drop_price_and_currency(offers: Any) -> None:
    meta = HtmlMetadataExtractor.extract(_html(offers), PRODUCT_URL)
    assert meta.price is None
    assert meta.currency is None


# 5. Redirects, SSRF, and anti-bot --------------------------------------------


@pytest.mark.asyncio
async def test_redirect_from_short_link_to_product_succeeds() -> None:
    short_url = "https://apple.co/airpods"
    result = await _preview(
        short_url,
        {
            short_url: (302, {"location": PRODUCT_URL}, b""),
            PRODUCT_URL: _ok(_html(_offer("279,00 €"))),
        },
    )
    assert result.is_fallback is False
    assert result.price == 279.0
    assert result.currency == "EUR"
    assert result.store_name == "Apple"


@pytest.mark.asyncio
async def test_redirect_to_same_product_with_tracking_succeeds() -> None:
    target = f"{PRODUCT_URL}?utm_source=redir&cid=999"
    result = await _preview(
        PRODUCT_URL,
        {PRODUCT_URL: (302, {"location": target}, b""), target: _ok(_html(_offer("279,00 €")))},
    )
    assert result.is_fallback is False
    assert result.price == 279.0
    assert result.currency == "EUR"
    assert result.store_name == "Apple"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"{BASE}/",
        f"{BASE}/es/shop/buy-iphone",
        BUY_URL,
        BUY_CONFIG_URL,
        f"{PRODUCT_URL}?storage=256gb",
        f"https://store.apple.com{PRODUCT_PATH}",
        f"{BASE}/us/shop/product/MTJV3ZM/A",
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
    cassette = Cassette.load(CASSETTES_DIR / "apple_antibot.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=x", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "Apple"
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
    assert result.store_name == "Apple"


@pytest.mark.asyncio
async def test_synthetic_product_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "apple_product.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == PRODUCT_URL
    assert result.title == "AirPods Pro (2.ª generación) con estuche MagSafe (USB-C)"
    assert result.price == 279.0
    assert result.currency == "EUR"
    assert result.store_name == "Apple"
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
        "https://www.lego.com/es-es/product/the-lord-of-the-rings-rivendell-10316",
    ],
)
def test_existing_marketplace_rules_remain_active(url: str) -> None:
    assert MarketplaceRegistry.get_rule(url) is not None
