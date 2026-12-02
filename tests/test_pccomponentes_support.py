"""Offline WISHENKA-415 tests for PcComponentes link parsing and preview support.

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
PRODUCT_PATH = "/portatil-alurin-flex-advance-amd-ryzen-5-7430"
CONFIG_PATH = "/configurador/AaBbCc123"
BASE = "https://www.pccomponentes.com"
PRODUCT_URL = BASE + PRODUCT_PATH
HOSTS = ("pccomponentes.com", "www.pccomponentes.com")
PUBLIC_HOSTS = {
    *HOSTS,
    "m.pccomponentes.com",
    "blog.pccomponentes.com",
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
        "name": "Portátil Alurin Flex Advance AMD Ryzen 5 7430",
        "offers": offers,
    }
    return (
        '<html><head><meta property="og:title" '
        'content="Portátil Alurin Flex Advance AMD Ryzen 5 7430">'
        f'<meta property="og:site_name" content="{site_name}">'
        '<meta property="og:image" content="https://plain.example/portatil.jpg">'
        '<script type="application/ld+json">' + json.dumps(data) + "</script></head></html>"
    )


def _offer(
    price: Any = "599.99",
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
    rule_cls = getattr(marketplaces, "PcComponentesRule", None)
    assert rule_cls is not None
    rule = MarketplaceRegistry.get_rule(url)
    assert isinstance(rule, rule_cls)
    assert MarketplaceRegistry.get_rule(host) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "PcComponentes"
    assert derive_store_name(url) == "PcComponentes"


@pytest.mark.parametrize(
    "host",
    [
        "m.pccomponentes.com",
        "blog.pccomponentes.com",
        "www.www.pccomponentes.com",
        "pccomponentes.pt",
        "pccomponentes.com.evil.example",
    ],
)
def test_out_of_scope_hosts_keep_generic_behavior(host: str) -> None:
    url = f"https://{host}{PRODUCT_PATH}?offer=1&utm_source=y"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{host}{PRODUCT_PATH}?offer=1"


# 2. Product URL recognition and clean_url ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            f"http://pccomponentes.com{PRODUCT_PATH}"
            "?utm_source=ig&gclid=1&fbclid=2&campa=c&ref=r&src=s&from=f&q=laptop&sort=asc&page=2",
            f"https://www.pccomponentes.com{PRODUCT_PATH}",
        ),
        (
            f"https://www.pccomponentes.com{CONFIG_PATH}?utm_medium=cpc&config=cfg1&id=42",
            f"https://www.pccomponentes.com{CONFIG_PATH}?config=cfg1&id=42",
        ),
        (
            f"https://pccomponentes.com{PRODUCT_PATH}"
            "?gclid=123&offer=O1&offer_id=O2&seller=S1&seller_id=S2&variant=V1",
            f"https://www.pccomponentes.com{PRODUCT_PATH}"
            "?offer=O1&offer_id=O2&seller=S1&seller_id=S2&variant=V1",
        ),
        (
            f"https://www.pccomponentes.com{PRODUCT_PATH}"
            "?sku=K1&sku_id=K2&color=negro&size=15&talla=M#frag",
            f"https://www.pccomponentes.com{PRODUCT_PATH}"
            "?sku=K1&sku_id=K2&color=negro&size=15&talla=M",
        ),
    ],
)
def test_clean_url_normalizes_and_retains_variant_params(raw: str, expected: str) -> None:
    clean = MarketplaceRegistry.clean_url(raw)
    assert clean == expected
    assert MarketplaceRegistry.clean_url(clean) == clean
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, marketplaces.PcComponentesRule)
    assert rule.product_identity(raw) is not None
    assert rule.product_identity(raw) == rule.product_identity(clean)


def test_product_identity_distinguishes_products_and_variants() -> None:
    rule = MarketplaceRegistry.get_rule(PRODUCT_URL)
    assert isinstance(rule, marketplaces.PcComponentesRule)
    other_product = f"{BASE}/monitor-gaming-asus-tuf-27-led-ips"
    variant_a = f"{PRODUCT_URL}?offer=101"
    variant_b = f"{PRODUCT_URL}?offer=202"
    assert rule.product_identity(PRODUCT_URL) != rule.product_identity(other_product)
    assert rule.product_identity(variant_a) != rule.product_identity(variant_b)


def test_clean_url_logs_removed_keys_with_pccomponentes_domain(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(f"{PRODUCT_URL}?utm_source=secret&campa=nav&offer=123")
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].url_domain == "pccomponentes"  # type: ignore[attr-defined]
    assert set(records[0].removed_keys) == {"utm_source", "campa"}  # type: ignore[attr-defined]
    assert "secret" not in caplog.text


# 3. Non-product and unsafe URLs ----------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}/",
        f"{BASE}/portatiles",
        f"{BASE}/tarjetas-graficas",
        f"{BASE}/buscar?q=rtx",
        f"{BASE}/configurador",
        f"{BASE}/blog/guia-compra-pc",
        f"{BASE}/portatil-alurin-flex-advance/../otro-producto",
        f"{BASE}/%2e%2e/portatil-alurin-flex-advance-amd-ryzen-5-7430",
        f"{BASE}/portatil-alurin%00-flex-advance-amd-ryzen-5-7430",
        f"https://www.pccomponentes.com:8080{PRODUCT_PATH}",
        f"https://user:pass@www.pccomponentes.com{PRODUCT_PATH}",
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
    url = f"{BASE}/buscar?q=rtx&utm_source=y"
    result = await _preview(url, {f"{BASE}/buscar?q=rtx": _ok(_html(_offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "not_a_product_link"
    assert result.store_name == "PcComponentes"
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
    assert meta.store_name == "PcComponentes"


def test_price_without_currency_is_dropped_under_strict_pricing() -> None:
    page = (
        '<html><head><meta property="og:title" content="Portátil Alurin">'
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
        _offer("12.34", None),
        _offer("12.34", "???"),
    ],
)
def test_ambiguous_or_currencyless_offers_drop_price_and_currency(offers: Any) -> None:
    meta = HtmlMetadataExtractor.extract(_html(offers), PRODUCT_URL)
    assert meta.price is None
    assert meta.currency is None


def test_non_eur_currency_is_rejected_or_handled_strictly() -> None:
    page = (
        '<html><head><meta property="og:title" content="Portátil Alurin">'
        '<meta property="product:price:amount" content="12.34">'
        "</head></html>"
    )
    meta = HtmlMetadataExtractor.extract(page, PRODUCT_URL)
    assert meta.price is None


# 5. Redirects, SSRF, and anti-bot --------------------------------------------


@pytest.mark.asyncio
async def test_redirect_to_same_product_with_tracking_succeeds() -> None:
    target = f"{PRODUCT_URL}?utm_source=redir"
    result = await _preview(
        PRODUCT_URL,
        {PRODUCT_URL: (302, {"location": target}, b""), target: _ok(_html(_offer("599,99 €")))},
    )
    assert result.is_fallback is False
    assert result.price == 599.99
    assert result.currency == "EUR"
    assert result.store_name == "PcComponentes"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"{BASE}/",
        f"{BASE}/portatiles",
        f"{BASE}/monitor-gaming-asus-tuf-27-led-ips",
        f"{PRODUCT_URL}?offer=999",
        f"https://m.pccomponentes.com{PRODUCT_PATH}",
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
    cassette = Cassette.load(CASSETTES_DIR / "pccomponentes_antibot.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=x", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "PcComponentes"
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
    assert result.store_name == "PcComponentes"


@pytest.mark.asyncio
async def test_synthetic_product_cassette() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "pccomponentes_product.yaml")
    result = await ItemPreviewService().fetch_preview(
        f"{PRODUCT_URL}?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == PRODUCT_URL
    assert result.title == "Portátil Alurin Flex Advance AMD Ryzen 5 7430"
    assert result.price == 599.99
    assert result.currency == "EUR"
    assert result.store_name == "PcComponentes"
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
    ],
)
def test_existing_marketplace_rules_remain_active(url: str) -> None:
    assert MarketplaceRegistry.get_rule(url) is not None
