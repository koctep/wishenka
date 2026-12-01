"""Automated failing repro for WISHENKA-410: Amazon.es link parsing support.

Offline only: cassettes and inline HTML, DNS is stubbed, no live network.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from wishenka.items.cassettes import Cassette, cassette_replay_routes
from wishenka.items.fetcher import PreviewTransportConfig, offline_replay_route
from wishenka.items.marketplaces import MarketplaceRegistry
from wishenka.items.parser import HtmlMetadataExtractor, derive_store_name
from wishenka.items.service import CHALLENGE_SIGNATURES, ItemPreviewService
from wishenka.items.ssrf import clear_dns_cache

pytestmark = pytest.mark.timeout(15)

CASSETTES_DIR = Path(__file__).resolve().parent / "cassettes" / "marketplaces"
ASIN = "B0ABCD1234"
CANON = f"https://www.amazon.es/dp/{ASIN}"
AMAZON_URL = CANON


@pytest.fixture(autouse=True)
def _offline_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    async def resolve(host: str, port: int = 80) -> list[str]:
        return ["8.8.8.8"]

    monkeypatch.setattr("wishenka.items.fetcher.resolve_and_validate_host", resolve)
    clear_dns_cache()


def _service_for(html: str, url: str) -> ItemPreviewService:
    fetcher = MagicMock()
    fetcher._fetch_html = AsyncMock(return_value=(html, url))
    return ItemPreviewService(url_metadata_service=fetcher)


def _price_html(price_text: str, extra: str = "") -> str:
    return (
        "<html><head><title>Amazon.es</title></head><body>"
        '<span id="productTitle">Producto de prueba</span>'
        f'<div id="corePrice_feature_div"><span class="a-price"><span class="a-offscreen">'
        f"{price_text}</span></span>{extra}</div></body></html>"
    )


# 1. Store name ---------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [f"https://www.amazon.es/dp/{ASIN}", f"https://amazon.es/dp/{ASIN}"],
)
def test_registry_store_name_is_amazon(url: str) -> None:
    assert MarketplaceRegistry.derive_store_name(url) == "Amazon"


# 2. URL canonicalization table -----------------------------------------------

CLEAN_CASES = [
    f"https://www.amazon.es/dp/{ASIN}",
    f"https://amazon.es/dp/{ASIN}",
    f"https://www.amazon.es/gp/product/{ASIN}",
    f"https://www.amazon.es/Sony-WH-1000XM5-Auriculares/dp/{ASIN}",
    f"https://www.amazon.es/-/en/Sony-WH-1000XM5/dp/{ASIN}",
    f"https://www.amazon.es/dp/{ASIN}/ref=sr_1_1",
    f"https://www.amazon.es/dp/{ASIN}?tag=x-21&ref=sr_1_1&pd_rd_w=a&pd_rd_r=b&pd_rd_wg=c",
    f"https://www.amazon.es/dp/{ASIN}?keywords=sony&crid=ABC&qid=1&sr=8-1&linkCode=ll1",
    f"https://www.amazon.es/dp/{ASIN}?smid=A1&language=en_GB",
]


@pytest.mark.parametrize("url", CLEAN_CASES)
def test_registry_clean_url_canonicalizes_product_links(url: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == CANON
    assert MarketplaceRegistry.clean_url(cleaned) == cleaned


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"https://www.amazon.es/dp/{ASIN}?th=1&psc=1&tag=x", f"{CANON}?th=1&psc=1"),
        (f"https://www.amazon.es/dp/{ASIN}?psc=1&tag=x", f"{CANON}?psc=1"),
        (f"https://www.amazon.es/dp/{ASIN}?th=1&tag=x", f"{CANON}?th=1"),
        # 9. variant params independently, fixed order th, psc
        (f"https://www.amazon.es/dp/{ASIN}?psc=1", f"{CANON}?psc=1"),
        (f"https://www.amazon.es/dp/{ASIN}?th=1", f"{CANON}?th=1"),
        (f"https://www.amazon.es/dp/{ASIN}?psc=1&th=1", f"{CANON}?th=1&psc=1"),
    ],
)
def test_registry_clean_url_keeps_variant_params_independently(url: str, expected: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(url)
    assert cleaned == expected
    assert MarketplaceRegistry.clean_url(cleaned) == cleaned


# 10. Scheme / host normalization (registry level) ----------------------------


@pytest.mark.parametrize(
    "url",
    [
        f"http://www.amazon.es/dp/{ASIN}",
        f"http://amazon.es/dp/{ASIN}",
        f"https://amazon.es/dp/{ASIN}",
        f"HTTPS://WWW.AMAZON.ES/dp/{ASIN}",
        f"http://www.amazon.es/dp/{ASIN}?tag=x#frag",
        f"https://amazon.es/dp/{ASIN}?tag=x#frag",
    ],
)
def test_registry_clean_url_normalizes_scheme_host_and_fragment(url: str) -> None:
    assert MarketplaceRegistry.clean_url(url) == CANON


# 3. Service wiring -----------------------------------------------------------


@pytest.mark.asyncio
async def test_preview_service_returns_canonical_url_for_tracked_link() -> None:
    dirty = f"https://amazon.es/Sony-Auriculares/dp/{ASIN}/ref=sr_1_1?tag=x-21&keywords=sony&qid=1"
    preview = await _service_for(_price_html("279,99 €"), dirty).fetch_preview(dirty)
    assert preview.url == CANON
    assert preview.store_name == "Amazon"


# 4. Product cassette ---------------------------------------------------------


@pytest.mark.asyncio
async def test_product_cassette_extracts_amazon_fields() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "amazon_es_product.yaml")
    routes = cassette_replay_routes(cassette)
    dirty = f"https://www.amazon.es/dp/{ASIN}?ref=sr_1_1&utm_source=share"
    preview = await ItemPreviewService().fetch_preview(dirty, routes=routes)

    assert preview.is_fallback is False
    assert preview.fallback_reason is None
    assert preview.url == CANON
    assert preview.title == "Auriculares inalámbricos Sony WH-1000XM5"
    assert preview.price == 279.99
    assert preview.currency == "EUR"
    assert preview.image_url == "https://m.media-amazon.com/images/I/61abcdSony._AC_SL1500_.jpg"
    assert preview.store_name == "Amazon"


def test_product_cassette_body_contains_no_challenge_signature() -> None:
    body = Cassette.load(CASSETTES_DIR / "amazon_es_product.yaml").interactions[0].response.body
    lowered = body.lower()
    assert [sig for sig in CHALLENGE_SIGNATURES if sig in lowered] == []


# 5. Anti-bot -----------------------------------------------------------------


def _assert_degraded(preview: Any) -> None:
    assert preview.is_fallback is True
    assert preview.fallback_reason == "anti_bot_challenge"
    assert preview.store_name == "Amazon"
    assert preview.url == CANON
    assert preview.title is None
    assert "captcha" not in (preview.title or "").lower()


@pytest.mark.asyncio
async def test_antibot_cassette_degrades_with_store_and_clean_url() -> None:
    cassette = Cassette.load(CASSETTES_DIR / "amazon_es_antibot.yaml")
    dirty = f"https://www.amazon.es/dp/{ASIN}?ref=sr_1_1&utm_source=share"
    preview = await ItemPreviewService().fetch_preview(
        dirty, routes=cassette_replay_routes(cassette)
    )
    _assert_degraded(preview)


@pytest.mark.asyncio
async def test_antibot_200_ok_validate_captcha_degrades() -> None:
    body = (
        "<html><head><title>Amazon.es</title></head><body>"
        '<form action="/errors/validateCaptcha">Introduce los caracteres que ves</form>'
        "</body></html>"
    )
    route = offline_replay_route({AMAZON_URL: (200, {"content-type": "text/html"}, body.encode())})
    preview = await ItemPreviewService().fetch_preview(
        f"{AMAZON_URL}?ref=x", routes=PreviewTransportConfig(default=route, mounts={})
    )
    _assert_degraded(preview)


# 6. Out-of-scope guard (green before and after) ------------------------------


@pytest.mark.parametrize(
    ("url", "store", "parser_store", "cleaned"),
    [
        (
            f"https://m.amazon.es/dp/{ASIN}?tag=x&th=1",
            None,
            "m.amazon.es",
            f"https://m.amazon.es/dp/{ASIN}?tag=x&th=1",
        ),
        (
            f"https://smile.amazon.es/dp/{ASIN}?ref=a&tag=x",
            None,
            "smile.amazon.es",
            f"https://smile.amazon.es/dp/{ASIN}?tag=x",
        ),
        (
            f"https://www.amazon.fr/dp/{ASIN}?tag=x&ref=y",
            None,
            "amazon.fr",
            f"https://www.amazon.fr/dp/{ASIN}?tag=x",
        ),
        (
            f"https://www.amazon.com/dp/{ASIN}?tag=x&ref=y&psc=1",
            None,
            "Amazon",
            f"https://www.amazon.com/dp/{ASIN}?tag=x&psc=1",
        ),
    ],
)
def test_out_of_scope_amazon_hosts_keep_previous_behavior(
    url: str, store: str | None, parser_store: str, cleaned: str
) -> None:
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.derive_store_name(url) is store
    assert derive_store_name(url) == parser_store
    assert MarketplaceRegistry.clean_url(url) == cleaned


# 7. Prices -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("price_text", "expected"),
    [("1.299,99 €", 1299.99), ("29,99€", 29.99), ("EUR 29,99", 29.99)],
)
def test_amazon_price_formats(price_text: str, expected: float) -> None:
    meta = HtmlMetadataExtractor.extract(_price_html(price_text), AMAZON_URL)
    assert meta.price == expected


@pytest.mark.parametrize(
    "html",
    [
        _price_html("29,99 € - 39,99 €"),
        _price_html(
            "29,99 €", '<span class="a-price"><span class="a-offscreen">39,99 €</span></span>'
        ),
    ],
    ids=["range", "two_prices"],
)
def test_amazon_ambiguous_price_is_none(html: str) -> None:
    assert HtmlMetadataExtractor.extract(html, AMAZON_URL).price is None


# 8. Currency -----------------------------------------------------------------


def test_amazon_currency_defaults_to_eur() -> None:
    assert HtmlMetadataExtractor.extract(_price_html("29,99"), AMAZON_URL).currency == "EUR"


def test_non_amazon_currency_default_unchanged() -> None:
    html = (
        '<html><head><meta property="og:title" content="P">'
        '<meta property="product:price:amount" content="29,99"></head></html>'
    )
    meta = HtmlMetadataExtractor.extract(html, "https://shop.example.com/p")
    assert meta.price == 29.99
    assert meta.currency == "RUB"


def test_explicit_page_currency_beats_eur_default() -> None:
    meta = HtmlMetadataExtractor.extract(_price_html("USD 29.99"), AMAZON_URL)
    assert meta.price == 29.99
    assert meta.currency == "USD"


# 11. Store name priority -----------------------------------------------------


def test_amazon_store_name_beats_og_site_name_and_brand() -> None:
    html = (
        '<html><head><meta property="og:site_name" content="Amazon.es">'
        '<script type="application/ld+json">{"@type":"Product","name":"X",'
        '"brand":{"@type":"Brand","name":"Sony"}}</script></head></html>'
    )
    assert HtmlMetadataExtractor.extract(html, AMAZON_URL).store_name == "Amazon"


def test_non_amazon_og_site_name_still_wins() -> None:
    html = '<html><head><meta property="og:site_name" content="Ozon Shop"></head></html>'
    meta = HtmlMetadataExtractor.extract(html, "https://www.ozon.ru/product/x-1/")
    assert meta.store_name == "Ozon Shop"


# 12. Observability contracts -------------------------------------------------


def _events(caplog: pytest.LogCaptureFixture, event: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if getattr(r, "event", None) == event]


def _record_text(record: logging.LogRecord) -> str:
    """Message plus every extra value of a record (scoped, ignores other events)."""
    base = vars(logging.makeLogRecord({}))
    extras = {k: v for k, v in vars(record).items() if k not in base}
    return record.getMessage() + " " + repr(extras)


def test_amazon_fallback_logs_filled_field_names_only(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        HtmlMetadataExtractor.extract(_price_html("29,99 €"), AMAZON_URL)
    records = _events(caplog, "amazon_fallback_applied")
    assert len(records) == 1
    assert records[0].filled_fields == ["title", "price"]  # type: ignore[attr-defined]
    assert "Producto de prueba" not in caplog.text
    assert "29,99" not in _record_text(records[0])


def test_amazon_ambiguous_price_logs_debug_without_price_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        HtmlMetadataExtractor.extract(_price_html("29,99 € - 39,99 €"), AMAZON_URL)
    records = _events(caplog, "amazon_price_ambiguous")
    assert len(records) == 1
    assert records[0].levelno == logging.DEBUG
    assert "39,99" not in _record_text(records[0])
    assert "29,99" not in _record_text(records[0])


def test_non_amazon_extraction_emits_no_amazon_events(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        HtmlMetadataExtractor.extract(_price_html("29,99 €"), "https://shop.example.com/p")
    assert not [r for r in caplog.records if str(getattr(r, "event", "")).startswith("amazon_")]


def test_amazon_url_clean_logs_param_names_not_values(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(f"{CANON}?tag=secret-21&th=1&ref=sr_1_1")
    records = _events(caplog, "marketplace_url_cleaned")
    assert len(records) == 1
    assert records[0].removed_keys == ["tag", "ref"]  # type: ignore[attr-defined]
    assert records[0].url_domain == "amazon.es"  # type: ignore[attr-defined]
    assert "secret-21" not in caplog.text


@pytest.mark.asyncio
async def test_amazon_antibot_logs_domain_and_reason_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    cassette = Cassette.load(CASSETTES_DIR / "amazon_es_antibot.yaml")
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        await ItemPreviewService().fetch_preview(
            f"{CANON}?tag=secret-21", routes=cassette_replay_routes(cassette)
        )
    records = _events(caplog, "anti_bot_challenge_detected")
    assert len(records) == 1
    assert records[0].url_domain == "amazon.es"  # type: ignore[attr-defined]
    assert records[0].fallback_reason == "anti_bot_challenge"  # type: ignore[attr-defined]
    assert "secret-21" not in caplog.text
