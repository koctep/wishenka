"""Offline WISHENKA-419 tests for Zara (zara.com/es) link parsing and preview support.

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
PRODUCT_PATH = "/es/es/camisa-lino-p01234567.html"
OTHER_PATH = "/es/es/vestido-midi-p09999999.html"
EN_PATH = "/es/en/linen-shirt-p01234567.html"
CA_PATH = "/es/ca/p01234567.html"
BASE = "https://www.zara.com"
PRODUCT_URL = BASE + PRODUCT_PATH
OTHER_URL = BASE + OTHER_PATH
EN_URL = BASE + EN_PATH
CA_URL = BASE + CA_PATH
HOSTS = ("zara.com", "www.zara.com")
PUBLIC_HOSTS = {
    *HOSTS,
    "m.zara.com",
    "static.zara.net",
    "zara.fr",
    "zara.co.uk",
    "go.zara",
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
        "name": "Camisa lino",
        "offers": offers,
    }
    return (
        '<html><head><meta property="og:title" content="Camisa lino">'
        f'<meta property="og:site_name" content="{site_name}">'
        '<meta property="og:image" content="https://plain.example/camisa-lino.jpg">'
        '<script type="application/ld+json">' + json.dumps(data) + "</script></head></html>"
    )


def _offer(
    price: Any = "29.95",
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
    rule_cls = getattr(marketplaces, "ZaraRule", None)
    assert rule_cls is not None
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, rule_cls)
    assert MarketplaceRegistry.get_rule(host) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "Zara"
    assert derive_store_name(url) == "Zara"


@pytest.mark.parametrize(
    "host",
    [
        "m.zara.com",
        "static.zara.net",
        "zara.fr",
        "zara.co.uk",
        "www.www.zara.com",
        "zara.com.evil.example",
    ],
)
def test_out_of_scope_hosts_keep_generic_behavior(host: str) -> None:
    url = f"https://{host}{PRODUCT_PATH}?v1=123&utm_source=y"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{host}{PRODUCT_PATH}?v1=123"


# 2. Product URL recognition and clean_url ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            f"http://zara.com{PRODUCT_PATH}"
            "?utm_source=ig&gclid=1&fbclid=2&ref=r&src=s&from=f"
            "&q=camisa&sort=asc&page=2&v2=999",
            PRODUCT_URL,
        ),
        (
            f"https://www.zara.com{EN_PATH}?utm_medium=cpc&color=white&v1=123456&v2=654321",
            f"{EN_URL}?v1=123456&color=white",
        ),
        (
            f"https://zara.com{CA_PATH}"
            "?sku_id=K2&sku=K1&talla=M&size=L&colour=blue&variant=V1#frag",
            f"{CA_URL}?variant=V1&colour=blue&size=L&talla=M&sku=K1&sku_id=K2",
        ),
        (
            "https://zara.com/ES/GL/camisa-p01234567.html?v1=111",
            f"{BASE}/es/gl/camisa-p01234567.html?v1=111",
        ),
    ],
)
def test_clean_url_normalizes_and_retains_variant_params(raw: str, expected: str) -> None:
    clean = MarketplaceRegistry.clean_url(raw)
    assert clean == expected
    assert MarketplaceRegistry.clean_url(clean) == clean
    rule = MarketplaceRegistry.get_rule(raw)
    rule_cls = getattr(marketplaces, "ZaraRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    assert rule.product_identity(raw) is not None
    assert rule.product_identity(raw) == rule.product_identity(clean)


def test_product_identity_distinguishes_products_and_variants() -> None:
    rule = MarketplaceRegistry.get_rule(PRODUCT_URL)
    rule_cls = getattr(marketplaces, "ZaraRule", None)
    assert rule_cls is not None
    assert isinstance(rule, rule_cls)
    variant_a = f"{PRODUCT_URL}?v1=111"
    variant_b = f"{PRODUCT_URL}?v1=222"
    assert rule.product_identity(PRODUCT_URL) != rule.product_identity(OTHER_URL)
    assert rule.product_identity(variant_a) != rule.product_identity(variant_b)
    assert rule.product_identity(f"{PRODUCT_URL}?v1=111&v2=1") == rule.product_identity(
        f"{PRODUCT_URL}?v1=111&v2=2"
    )


def test_clean_url_logs_removed_keys_with_zara_domain(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(f"{PRODUCT_URL}?utm_source=secret&v2=999&v1=123456")
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].url_domain == "zara"  # type: ignore[attr-defined]
    assert set(records[0].removed_keys) == {"utm_source", "v2"}  # type: ignore[attr-defined]
    assert "secret" not in caplog.text


# 3. Non-product, out-of-region, and unsafe URLs ------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}/",
        f"{BASE}/es/",
        f"{BASE}/es/es/",
        f"{PRODUCT_URL}/",
        f"{BASE}/es/es/woman-dresses-l1066.html",
        f"{BASE}/es/es/search?searchTerm=camisa",
        f"{BASE}/es/es/shop/cart",
        f"{BASE}/share/camisa-lino-p01234567.html",
        f"{BASE}/fr/fr/chemise-p01234567.html",
        f"{BASE}/us/en/shirt-p01234567.html",
        f"{BASE}/uk/en/shirt-p01234567.html",
        f"{BASE}/es/es/solo-slug.html",
        f"{BASE}/es/es/camisa/../otro-p01234567.html",
        f"{BASE}/%2e%2e{PRODUCT_PATH}",
        f"{BASE}/es/es/camisa%00-p01234567.html",
        f"https://www.zara.com:8080{PRODUCT_PATH}",
        f"https://user:pass@www.zara.com{PRODUCT_PATH}",
    ],
)
def test_non_product_or_unsafe_urls_have_no_identity(url: str) -> None:
    rule = MarketplaceRegistry.get_rule(url)
    rule_cls = getattr(marketplaces, "ZaraRule", None)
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
    url = f"{BASE}/es/es/search?searchTerm=camisa&utm_source=y"
    result = await _preview(url, {f"{BASE}/es/es/search": _ok(_html(_offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "not_a_product_link"
    assert result.store_name == "Zara"
    assert result.currency == DEFAULT_CURRENCY
    assert calls == []


# 4. Strict pricing and Spanish EUR format ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("29,95 €", 29.95),
        ("1.234,56 €", 1234.56),
        ("1 234,56 €", 1234.56),
        ("€ 9,99", 9.99),
        ("29,95 EUR", 29.95),
        ("EUR 29,95", 29.95),
    ],
)
def test_spanish_eur_prices_are_parsed_and_store_name_preserved(raw: str, expected: float) -> None:
    meta = HtmlMetadataExtractor.extract(_html(_offer(raw), site_name="Other"), PRODUCT_URL)
    assert meta.price == expected
    assert meta.currency == "EUR"
    assert meta.store_name == "Zara"


def test_price_without_currency_is_dropped_under_strict_pricing() -> None:
    page = (
        '<html><head><meta property="og:title" content="Camisa lino">'
        '<meta property="product:price:amount" content="29.95">'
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
            "lowPrice": "19.95",
            "highPrice": "29.95",
            "priceCurrency": "EUR",
        },
        [_offer("19.95", "EUR"), _offer("29.95", "EUR")],
        _offer("$29.95", None),
        _offer("29.95", None),
        _offer("29.95", "???"),
    ],
)
def test_ambiguous_or_currencyless_offers_drop_price_and_currency(offers: Any) -> None:
    meta = HtmlMetadataExtractor.extract(_html(offers), PRODUCT_URL)
    assert meta.price is None
    assert meta.currency is None


# 5. Redirects, SSRF, and anti-bot --------------------------------------------


@pytest.mark.asyncio
async def test_redirect_from_short_link_to_product_succeeds() -> None:
    short_url = "https://go.zara/abc123"
    result = await _preview(
        short_url,
        {
            short_url: (302, {"location": PRODUCT_URL}, b""),
            PRODUCT_URL: _ok(_html(_offer("29,95 €"))),
        },
    )
    assert result.is_fallback is False
    assert result.price == 29.95
    assert result.currency == "EUR"
    assert result.store_name == "Zara"


@pytest.mark.asyncio
async def test_redirect_to_same_product_with_tracking_succeeds() -> None:
    target = f"{PRODUCT_URL}?utm_source=redir&v2=999"
    result = await _preview(
        PRODUCT_URL,
        {PRODUCT_URL: (302, {"location": target}, b""), target: _ok(_html(_offer("29,95 €")))},
    )
    assert result.is_fallback is False
    assert result.price == 29.95
    assert result.currency == "EUR"
    assert result.store_name == "Zara"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"{BASE}/es/es/",
        f"{BASE}/es/es/woman-dresses-l1066.html",
        OTHER_URL,
        f"{PRODUCT_URL}?v1=123456",
        f"{BASE}/fr/fr/chemise-p01234567.html",
        f"https://m.zara.com{PRODUCT_PATH}",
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
    cassette = Cassette.load(CASSETTES_DIR / "zara_antibot.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=x", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "Zara"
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
    assert result.store_name == "Zara"


@pytest.mark.asyncio
async def test_synthetic_product_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "zara_product.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == PRODUCT_URL
    assert result.title == "Camisa lino"
    assert result.price == 29.95
    assert result.currency == "EUR"
    assert result.store_name == "Zara"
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
    ],
)
def test_existing_marketplace_rules_remain_active(url: str) -> None:
    assert MarketplaceRegistry.get_rule(url) is not None
