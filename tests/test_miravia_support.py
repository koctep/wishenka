"""Offline WISHENKA-413 regression tests; HTML is synthetic, not a live Miravia response."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from wishenka.items.cassettes import Cassette, cassette_replay_routes
from wishenka.items.exceptions import SSRFError
from wishenka.items.fetcher import PreviewTransportConfig, offline_replay_route
from wishenka.items.marketplaces import MarketplaceRegistry, MiraviaRule
from wishenka.items.models import ExtractedMetadata
from wishenka.items.parser import HtmlMetadataExtractor, derive_store_name
from wishenka.items.preview_cache import CacheEntry, PreviewCache
from wishenka.items.service import ItemPreviewService
from wishenka.items.ssrf import clear_dns_cache, resolve_and_validate_host

pytestmark = pytest.mark.timeout(15)

PID = "1234567890"
SKU = "9876543210"
PATH = f"/p/some-product-name-i{PID}-s{SKU}.html"
BASE = "https://www.miravia.es"
URL = BASE + PATH
HOSTS = ("miravia.es", "www.miravia.es")
PUBLIC_HOSTS = {*HOSTS, "m.miravia.es", "plain.example", "ozon.ru", "www.ozon.ru"}
HEADERS = {"content-type": "text/html; charset=utf-8"}
Responses = Mapping[str, tuple[int, Mapping[str, str], bytes]]


@pytest.fixture(autouse=True)
def offline_dns(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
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


def html(offers: Any, *, site_name: str = "Other") -> str:
    data = {"@type": "Product", "name": "Test product", "offers": offers}
    return (
        '<html><head><meta property="og:title" content="Test product">'
        f'<meta property="og:site_name" content="{site_name}">'
        '<meta property="og:image" content="https://plain.example/product.jpg">'
        '<script type="application/ld+json">' + json.dumps(data) + "</script></head></html>"
    )


def offer(
    price: Any = "12.34", currency: str | None = "EUR", url: str | None = URL
) -> dict[str, Any]:
    value: dict[str, Any] = {"@type": "Offer", "price": price}
    if currency is not None:
        value["priceCurrency"] = currency
    if url is not None:
        value["url"] = url
    return value


def ok(body: str) -> tuple[int, Mapping[str, str], bytes]:
    return (200, HEADERS, body.encode())


async def preview(url: str, responses: Responses) -> Any:
    routes = PreviewTransportConfig(default=offline_replay_route(responses), mounts={})
    return await ItemPreviewService().fetch_preview(url, routes=routes)


@pytest.mark.parametrize("host", HOSTS)
def test_recognizes_exact_hosts(host: str) -> None:
    url = f"https://{host}{PATH}"
    assert MarketplaceRegistry.get_rule(url) is not None
    assert MarketplaceRegistry.get_rule(host) is not None
    assert MarketplaceRegistry.derive_store_name(url) == "Miravia"
    assert derive_store_name(url) == "Miravia"


@pytest.mark.parametrize(
    "host", ["m.miravia.es", "miravia.es.", "miravia.com", "www.www.miravia.es"]
)
def test_out_of_scope_hosts_keep_generic_behavior(host: str) -> None:
    url = f"https://{host}{PATH}?spm=x&utm_source=y"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{host}{PATH}?spm=x"


@pytest.mark.parametrize("host", HOSTS)
def test_clean_retains_variant_raw_query_and_fragment(host: str) -> None:
    base = f"https://{host}{PATH}"
    raw = f"{base}?UTM_SOURCE=x&sku=blue&spm=a&q=a%20b&gclid=y#variant=red"
    expected = f"{base}?sku=blue&spm=a&q=a%20b#variant=red"
    clean = MarketplaceRegistry.clean_url(raw)
    assert clean == expected
    assert MarketplaceRegistry.clean_url(clean) == clean
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, MiraviaRule)
    assert rule.product_identity(raw) == rule.product_identity(clean)
    assert rule.product_identity(clean) != rule.product_identity(
        clean.replace("sku=blue", "sku=red")
    )
    assert rule.product_identity(clean) != rule.product_identity(clean.replace("#variant=red", ""))


@pytest.mark.parametrize(
    "path", ["/", "/search", "/p/slug.html", "/p/x-i12345.html", "/p/%2e%2e/x-i1234567890.html"]
)
def test_unrecognized_paths_stay_byte_for_byte(path: str) -> None:
    raw = f"{BASE}{path}?utm_source=x&q=a%20b#variant=red"
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, MiraviaRule)
    assert rule.product_identity(raw) is None
    assert MarketplaceRegistry.clean_url(raw) == raw


@pytest.mark.parametrize("raw", ["12,345 €", "1.234 €", "1 234.567 €"])
def test_ambiguous_number_is_not_guessed(raw: str) -> None:
    meta = HtmlMetadataExtractor.extract(html(offer(raw)), URL)
    assert meta.price is None
    assert meta.currency is None


@pytest.mark.parametrize("raw", ["12,34 €", "€ 9,99", "1.234,56 €"])
def test_explicit_spanish_price_is_parsed(raw: str) -> None:
    expected = {"12,34 €": 12.34, "€ 9,99": 9.99, "1.234,56 €": 1234.56}[raw]
    meta = HtmlMetadataExtractor.extract(html(offer(raw)), URL)
    assert meta.price == expected
    assert meta.currency == "EUR"
    assert meta.store_name == "Miravia"


@pytest.mark.parametrize(
    "offers",
    [
        [offer("10", "EUR"), offer("10", "USD")],
        [offer("10", "EUR"), offer("10", None)],
        [offer("10", "EUR"), offer("11", "EUR")],
        offer("12.34", None),
        offer("12.34", "???"),
        offer("12.34", "EUR", None),
        offer("12.34", "EUR", "https://www.miravia.es/p/other-i1234567891.html"),
    ],
)
def test_ambiguous_or_unbound_offer_leaves_price_and_currency_empty(offers: Any) -> None:
    meta = HtmlMetadataExtractor.extract(html(offers), URL)
    assert meta.price is None
    assert meta.currency is None


def test_conflicting_second_json_ld_block_is_not_ignored() -> None:
    first = html(offer("10", "EUR"))
    second = html(offer("10", "USD"))
    meta = HtmlMetadataExtractor.extract(first + second, URL)
    assert meta.price is None
    assert meta.currency is None


@pytest.mark.asyncio
async def test_synthetic_bound_product_preview() -> None:
    result = await preview(URL + "?utm_source=x", {URL: ok(html(offer("12,34 €")))})
    assert result.is_fallback is False
    assert result.url == URL
    assert result.title == "Test product"
    assert result.store_name == "Miravia"
    assert result.price == 12.34
    assert result.currency == "EUR"
    assert result.image_url is not None


@pytest.mark.asyncio
async def test_non_product_url_is_not_fetched(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    from wishenka.items.fetcher import _ReplayTransport

    original = _ReplayTransport.handle_async_request

    async def record(self: Any, request: Any) -> Any:
        calls.append(str(request.url))
        return await original(self, request)

    monkeypatch.setattr(_ReplayTransport, "handle_async_request", record)
    url = BASE + "/search?q=x&utm_source=y"
    result = await preview(url, {BASE + "/search?q=x": ok(html(offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "not_a_product_link"
    assert calls == []
    assert result.url == url
    assert result.store_name == "Miravia"
    assert result.price is None and result.currency is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target", [BASE + "/", BASE + PATH.replace(SKU, "1234567899"), URL + "?sku=blue"]
)
async def test_redirect_to_other_product_or_variant_is_rejected(target: str) -> None:
    result = await preview(URL, {URL: (302, {"location": target}, b""), target: ok(html(offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert result.url == URL
    assert result.price is None and result.currency is None


@pytest.mark.asyncio
async def test_literal_loopback_redirect_remains_ssrf_blocked() -> None:
    result = await preview(URL, {URL: (302, {"location": "http://127.0.0.1/"}, b"")})
    assert result.is_fallback is True
    assert result.fallback_reason == "ssrf_blocked"


@pytest.mark.asyncio
async def test_anti_bot_fallback_has_no_invented_currency() -> None:
    result = await preview(URL, {URL: (403, HEADERS, b"Access Denied")})
    assert result.is_fallback is True
    assert result.fallback_reason == "anti_bot_challenge"
    assert result.store_name == "Miravia"
    assert result.price is None and result.currency is None


@pytest.mark.asyncio
async def test_synthetic_product_cassette() -> None:
    path = Path(__file__).parent / "cassettes/marketplaces/miravia_product.yaml"
    cassette = Cassette.load(path)
    url = f"https://miravia.es/es/p/x-i{PID}-s{SKU}.html"
    result = await ItemPreviewService().fetch_preview(
        url + "?utm_source=share", routes=cassette_replay_routes(cassette)
    )
    assert result.is_fallback is False
    assert result.url == url
    assert result.title == "Synthetic product"
    assert result.price == 14.99 and result.currency == "EUR"
    assert result.store_name == "Miravia"
    assert result.image_url is not None


@pytest.mark.asyncio
async def test_cached_redirect_with_other_variant_is_rejected() -> None:
    routes = PreviewTransportConfig(default=offline_replay_route({}), mounts={})
    cache = PreviewCache()
    target = URL.replace(SKU, "1234567899")
    cache.entries[f"{routes.cache_identity}:{URL}"] = CacheEntry(
        ExtractedMetadata(title="Other variant", price=12.34, currency="EUR"),
        (URL, target),
        10**12,
    )
    result = await ItemPreviewService(routes=routes, cache=cache).fetch_preview(URL)
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert result.price is None and result.currency is None


@pytest.mark.parametrize("suffix", ["?sku=blue", "?variant=blue", "#variant=blue"])
def test_unverified_variant_selector_cannot_supply_price(suffix: str) -> None:
    meta = HtmlMetadataExtractor.extract(html(offer(url=URL + suffix)), URL + suffix)
    assert meta.price is None and meta.currency is None


def test_offer_tree_exceeding_budget_does_not_accept_first_price() -> None:
    offers = [offer()] + [offer("12.34", "EUR") for _ in range(200)]
    meta = HtmlMetadataExtractor.extract(html(offers), URL)
    assert meta.price is None and meta.currency is None


@pytest.mark.parametrize(
    "path",
    [
        "/es/",
        "/c/electronics",
        "/shop/seller",
        "/p/x-i1234567890.htm",
        "/p/x-i1234567890.HTML",
        "/p/x-I1234567890.html",
        "/p/x-i1234567890.html/",
        "//p/x-i1234567890.html",
        "/p//x-i1234567890.html",
        "/./x-i1234567890.html",
        "/../x-i1234567890.html",
        "/%2e/x-i1234567890.html",
        "/%2E/x-i1234567890.html",
        "/%2e%2e/x-i1234567890.html",
        "/.%2e/x-i1234567890.html",
        "/%2e./x-i1234567890.html",
        "/a/b/c/x-i1234567890.html",
        "/p/x-i1234567890-s.html",
        "/p/x-i1234567890-sabc.html",
        "/p/x-i123456789012345678901.html",
        "/p/x-i١٢٣٤٥٦.html",
        "/p/x-i123456%2F7890.html",
        "/p/x-i123456%00.html",
        "/p/x-i123456%zz.html",
    ],
)
def test_unsafe_or_unrecognized_urls_are_not_changed(path: str) -> None:
    raw = f"{BASE}{path}?utm_source=x&q=a%20b#variant=red"
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, MiraviaRule)
    assert rule.product_identity(raw) is None
    assert MarketplaceRegistry.clean_url(raw) == raw


@pytest.mark.parametrize(
    "host", ["m.miravia.es", "www.m.miravia.es", "www.es.miravia.es", "miravia.com", "miravia.es."]
)
def test_other_domains_keep_baseline(host: str) -> None:
    raw = f"https://{host}{PATH}?spm=a&utm_source=x&sku=5"
    assert MarketplaceRegistry.get_rule(raw) is None
    assert MarketplaceRegistry.clean_url(raw) == f"https://{host}{PATH}?spm=a&sku=5"


@pytest.mark.parametrize("suffix", ["?sku=blue", "?variant=blue", "#variant=blue"])
@pytest.mark.asyncio
async def test_cached_redirect_variant_selector_is_rejected(suffix: str) -> None:
    routes = PreviewTransportConfig(default=offline_replay_route({}), mounts={})
    cache = PreviewCache()
    cache.entries[f"{routes.cache_identity}:{URL}"] = CacheEntry(
        ExtractedMetadata(title="Other variant", price=12.34, currency="EUR"),
        (URL, URL + suffix),
        10**12,
    )
    result = await ItemPreviewService(routes=routes, cache=cache).fetch_preview(URL)
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert result.price is None and result.currency is None


@pytest.mark.parametrize("suffix", ["?sku=blue", "?variant=blue", "#variant=blue"])
@pytest.mark.asyncio
async def test_fresh_redirect_variant_selector_is_rejected(suffix: str) -> None:
    target = URL + suffix
    result = await preview(URL, {URL: (302, {"location": target}, b""), target: ok(html(offer()))})
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert result.price is None and result.currency is None


def test_branching_offer_tree_exhausts_global_budget() -> None:
    branches = [[offer()] for _ in range(201)]
    meta = HtmlMetadataExtractor.extract(html(branches), URL)
    assert meta.price is None and meta.currency is None


def test_deep_offer_tree_fails_closed_instead_of_falling_back() -> None:
    deep: Any = offer()
    for _ in range(17):
        deep = [deep]
    body = html(deep).replace(
        "</head>",
        '<meta property="product:price:amount" content="12.34">'
        '<meta property="product:price:currency" content="EUR"></head>',
    )
    meta = HtmlMetadataExtractor.extract(body, URL)
    assert meta.price is None and meta.currency is None


def test_currency_migration_preserves_existing_item_and_child_rows(tmp_path: Path) -> None:
    import sqlite3

    from alembic import command

    from wishenka.wishlists.migrations import _configured

    db = tmp_path / "miravia-upgrade.sqlite"
    config = _configured(f"sqlite+aiosqlite:///{db}")
    command.upgrade(config, "add_outbox_retention_indexes")
    with sqlite3.connect(db) as connection:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute(
            "INSERT INTO wl_lists (id, owner_id, title, public_token, invite_token, "
            "created_at, updated_at) "
            "VALUES (1, 101, 'Legacy', 'pub', 'inv', 'now', 'now')"
        )
        connection.execute(
            "INSERT INTO wl_items (id, wishlist_id, title, created_at, updated_at) "
            "VALUES (7, 1, 'Seeded legacy wish', 'now', 'now')"
        )
        connection.execute(
            "INSERT INTO wl_reservations (id, wish_item_id, user_id, quantity, created_at, "
            "updated_at) "
            "VALUES (1, 7, 101, 1, 'now', 'now')"
        )
        connection.execute(
            "INSERT INTO wl_receipts (id, wish_item_id, quantity, received_at) "
            "VALUES (2, 7, 1, 'now')"
        )
        connection.execute(
            "INSERT INTO notification_outbox "
            "(id, event_type, receipt_id, wishlist_id, wish_item_id, giver_user_id, "
            "status, next_attempt_at, created_at, updated_at) "
            "VALUES (3, 'receipt', 2, 1, 7, 101, 'pending', 0, 'now', 'now')"
        )
        connection.commit()
        original_indexes = connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='index' "
            "AND tbl_name='wl_items' ORDER BY name"
        ).fetchall()
    command.upgrade(config, "head")
    with sqlite3.connect(db) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        assert connection.execute(
            "SELECT id, title, currency FROM wl_items WHERE id=7"
        ).fetchall() == [(7, "Seeded legacy wish", "RUB")]
        assert connection.execute("SELECT id, wish_item_id FROM wl_reservations").fetchall() == [
            (1, 7)
        ]
        assert connection.execute("SELECT id, wish_item_id FROM wl_receipts").fetchall() == [(2, 7)]
        assert connection.execute(
            "SELECT id, receipt_id, wish_item_id FROM notification_outbox"
        ).fetchall() == [(3, 2, 7)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert (
            connection.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='index' "
                "AND tbl_name='wl_items' ORDER BY name"
            ).fetchall()
            == original_indexes
        )
        columns = {row[1]: row for row in connection.execute("PRAGMA table_info(wl_items)")}
        assert columns["currency"][3] == 0  # must permit SQL NULL
        connection.execute("UPDATE wl_items SET currency=NULL WHERE id=7")
        connection.commit()
        assert connection.execute("SELECT currency FROM wl_items WHERE id=7").fetchone() == (None,)


def test_currency_migration_downgrade_refuses_data_loss(tmp_path: Path) -> None:
    import sqlite3

    from alembic import command

    from wishenka.wishlists.migrations import _configured

    db = tmp_path / "miravia-downgrade.sqlite"
    config = _configured(f"sqlite+aiosqlite:///{db}")
    command.upgrade(config, "head")
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO wl_lists (id, owner_id, title, public_token, invite_token, "
            "created_at, updated_at) "
            "VALUES (1, 101, 'Legacy', 'pub', 'inv', 'now', 'now')"
        )
        connection.execute(
            "INSERT INTO wl_items (id, wishlist_id, title, created_at, updated_at) "
            "VALUES (7, 1, 'Wish', 'now', 'now')"
        )
        connection.execute("UPDATE wl_items SET currency=NULL WHERE id=7")
        connection.commit()
    with pytest.raises(NotImplementedError, match="(?i)backup"):
        command.downgrade(config, "add_outbox_retention_indexes")
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT id, title, currency FROM wl_items").fetchall() == [
            (7, "Wish", None)
        ]


def test_currency_migration_failure_after_drop_rolls_back_schema_and_data(tmp_path: Path) -> None:
    import sqlite3

    from alembic import command
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    from wishenka.wishlists.migrations import _configured

    db = tmp_path / "miravia-interrupted.sqlite"
    config = _configured(f"sqlite+aiosqlite:///{db}")
    command.upgrade(config, "add_outbox_retention_indexes")
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO wl_lists (id, owner_id, title, public_token, invite_token, "
            "created_at, updated_at) "
            "VALUES (1, 101, 'Legacy', 'pub', 'inv', 'now', 'now')"
        )
        connection.execute(
            "INSERT INTO wl_items (id, wishlist_id, title, created_at, updated_at) "
            "VALUES (7, 1, 'Wish', 'now', 'now')"
        )
        connection.commit()
        original_schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='wl_items'"
        ).fetchone()
        original_revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()

    def fail_after_drop(
        _conn: Any,
        _cursor: Any,
        statement: str,
        _parameters: Any,
        _context: Any,
        _executemany: bool,
    ) -> None:
        if statement.strip().upper().startswith("DROP TABLE WL_ITEMS"):
            raise RuntimeError("injected failure after old table drop")

    # after_cursor_execute fires after the DROP actually ran, inside the migration transaction.
    event.listen(Engine, "after_cursor_execute", fail_after_drop)
    try:
        with pytest.raises(RuntimeError, match="injected failure"):
            command.upgrade(config, "head")
    finally:
        event.remove(Engine, "after_cursor_execute", fail_after_drop)
    with sqlite3.connect(db) as connection:
        assert (
            connection.execute("SELECT sql FROM sqlite_master WHERE name='wl_items'").fetchone()
            == original_schema
        )
        assert (
            connection.execute("SELECT version_num FROM alembic_version").fetchone()
            == original_revision
        )
        assert connection.execute("SELECT id, title FROM wl_items").fetchall() == [(7, "Wish")]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def _tree_stats(value: Any, depth: int = 0) -> tuple[int, int]:
    """Count original JSON values independently of the extractor's traversal."""
    children: Any
    if isinstance(value, dict):
        children = value.values()
    elif isinstance(value, list):
        children = value
    else:
        return 1, depth
    stats = [_tree_stats(child, depth + 1) for child in children]
    return 1 + sum(count for count, _ in stats), max(
        [depth, *(child_depth for _, child_depth in stats)]
    )


def _json_ld_body(*blocks: Any) -> str:
    scripts = "".join(
        '<script type="application/ld+json">' + json.dumps(block) + "</script>" for block in blocks
    )
    return "<html><head>" + scripts + "</head></html>"


def _product() -> dict[str, Any]:
    return {"@type": "Product", "name": "Test product", "offers": offer()}


def _budget_body(total: int, *, multiple_blocks: bool = False) -> str:
    product = _product()
    blocks: tuple[Any, ...]
    if multiple_blocks:
        # The second block is not a Product or Offer and adds no price ambiguity.
        padding = {"padding": [0] * (total - _tree_stats(product)[0] - 2)}
        blocks = (product, padding)
    else:
        product["padding"] = [0] * (total - _tree_stats(product)[0] - 1)
        blocks = (product,)
    assert sum(_tree_stats(block)[0] for block in blocks) == total
    return _json_ld_body(*blocks)


def _depth_body(max_depth: int) -> str:
    product = _product()
    nested: Any = 0
    for _ in range(max_depth - 1):
        nested = [nested]
    product["padding"] = nested
    assert _tree_stats(product)[1] == max_depth
    return _json_ld_body(product)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (_budget_body(200), (12.34, "EUR")),
        (_budget_body(201), (None, None)),
        (_depth_body(16), (12.34, "EUR")),
        (_depth_body(17), (None, None)),
        (_budget_body(200, multiple_blocks=True), (12.34, "EUR")),
        (_budget_body(201, multiple_blocks=True), (None, None)),
    ],
    ids=["200-nodes", "201-nodes", "depth-16", "depth-17", "blocks-200", "blocks-201"],
)
def test_tree_limits_in_extractor(body: str, expected: tuple[float | None, str | None]) -> None:
    meta = HtmlMetadataExtractor.extract(body, URL)
    assert (meta.price, meta.currency) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (_budget_body(200), (12.34, "EUR")),
        (_budget_body(201), (None, None)),
        (_depth_body(16), (12.34, "EUR")),
        (_depth_body(17), (None, None)),
        (_budget_body(200, multiple_blocks=True), (12.34, "EUR")),
        (_budget_body(201, multiple_blocks=True), (None, None)),
    ],
    ids=["200-nodes", "201-nodes", "depth-16", "depth-17", "blocks-200", "blocks-201"],
)
async def test_tree_budget_is_enforced_by_preview_service(
    body: str, expected: tuple[float | None, str | None]
) -> None:
    result = await preview(URL, {URL: ok(body)})
    assert (result.price, result.currency) == expected


@pytest.mark.parametrize("first_currency, second_currency", [("EUR", "USD"), ("USD", "EUR")])
@pytest.mark.asyncio
async def test_conflicting_json_ld_blocks_reject_price_in_service(
    first_currency: str, second_currency: str
) -> None:
    body = html(offer(currency=first_currency)) + html(offer(currency=second_currency))
    result = await preview(URL, {URL: ok(body)})
    assert (result.price, result.currency) == (None, None)


@pytest.mark.parametrize(
    "host",
    [
        "www.www.miravia.es",
        "www.foo.miravia.es",
        "es.miravia.es",
        "share.miravia.es",
        "s.miravia.es",
        "www.miravia.es.",
        "miravia.es.evil.example",
        "notmiravia.es",
        "www.miravia.com",
        "miravia.cn",
        "miravia.mx",
    ],
)
def test_remaining_outside_hosts_keep_generic_cleaning(host: str) -> None:
    raw = f"https://{host}{PATH}?spm=a&utm_source=x&sku=5"
    assert MarketplaceRegistry.get_rule(raw) is None
    assert MarketplaceRegistry.clean_url(raw) == f"https://{host}{PATH}?spm=a&sku=5"


@pytest.mark.parametrize("host", ["www.temu.com", "aliexpress.com", "www.ozon.ru"])
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234 €", 1234),
        ("12,345 €", 12345),
        ("0,500 €", 0.5),
        ("1,234.56 €", 1234.56),
        ("01.234 €", 1234),
        ("1.234.567 €", 1234567),
    ],
)
def test_existing_stores_preserve_price_number_parsing(
    host: str, raw: str, expected: float
) -> None:
    from wishenka.items.parser import parse_decimal_price

    assert parse_decimal_price(raw) == expected
    # Exercise store-specific extraction as well as the shared parser.
    meta = HtmlMetadataExtractor.extract(html(offer(raw)), f"https://{host}/p/example")
    assert (meta.price, meta.currency) == (expected, "EUR")


@pytest.mark.parametrize("pid", ["123456", "12345678901234567890"])
def test_product_id_length_boundaries_are_accepted(pid: str) -> None:
    raw = f"{BASE}/p/x-i{pid}.html?utm_source=x"
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, MiraviaRule)
    assert rule.product_identity(raw) is not None
    assert MarketplaceRegistry.clean_url(raw) == f"{BASE}/p/x-i{pid}.html"


@pytest.mark.parametrize(
    "path",
    [
        "/p/x-i123456%0A.html",
        "/p/x-i123456%0D.html",
        "/p/x-i123456%1F.html",
        "/p/x-i123456%7F.html",
        "/p/x-i123456%20.html",
        "/p/x-i123456%5C.html",
        "/p/x-i123456%25.html",
        "/p/x-i123456%252F.html",
        "/p/x-i123456%3F.html",
        "/p/x-i123456%23.html",
        "/p/x-i123456%.html",
        "/p/x-i123456%C3.html",
        "/p/abc..def-i123456.html",
        "/p/abc%2e%2edef-i123456.html",
        "/p/x-i１２３４５６.html",
        "/p/x-i123456.html;params",
        "/p/abc\\x-i123456.html",
        "/p/%2e%2e/x-i123456.html",
    ],
)
def test_unsafe_path_is_unchanged_and_not_product(path: str) -> None:
    raw = f"{BASE}{path}?utm_source=x#variant=red"
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, MiraviaRule)
    assert rule.product_identity(raw) is None
    assert MarketplaceRegistry.clean_url(raw) == raw


@pytest.mark.parametrize("query", ["a=b|c", "a=%0A", "a=%zz", "a=<x>", "a=b;c", "a=b?c", "a=[x]"])
def test_unsafe_preserved_query_degrades_without_rewriting(query: str) -> None:
    raw = f"{URL}?{query}"
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, MiraviaRule)
    assert rule.product_identity(raw) is None
    assert MarketplaceRegistry.clean_url(raw) == raw


@pytest.mark.parametrize(
    "key", ["spm", "SPM", "scm", "scm_id", "scm-url", "pvid", "clickTrackInfo"]
)
def test_unverified_tracking_keys_are_preserved(key: str) -> None:
    raw = f"{URL}?utm_source=x&{key}=a%20b"
    assert MarketplaceRegistry.clean_url(raw) == f"{URL}?{key}=a%20b"


def test_currency_migration_aborts_before_modifying_invalid_foreign_keys(tmp_path: Path) -> None:
    import sqlite3

    from alembic import command

    from wishenka.wishlists.migrations import _configured

    db = tmp_path / "miravia-orphan.sqlite"
    config = _configured(f"sqlite+aiosqlite:///{db}")
    command.upgrade(config, "add_outbox_retention_indexes")
    with sqlite3.connect(db) as connection:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute(
            "INSERT INTO wl_reservations (id, wish_item_id, user_id, quantity, created_at, "
            "updated_at) VALUES (1, 999, 101, 1, 'now', 'now')"
        )
        connection.commit()
        original_schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='wl_items'"
        ).fetchone()
        original_revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    with pytest.raises(Exception, match="(?i)foreign.key"):
        command.upgrade(config, "head")
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT id, wish_item_id FROM wl_reservations").fetchall() == [
            (1, 999)
        ]
        assert (
            connection.execute("SELECT sql FROM sqlite_master WHERE name='wl_items'").fetchone()
            == original_schema
        )
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            original_revision
        )


def test_currency_migration_offline_sql_contains_rebuild_and_guards(tmp_path: Path) -> None:
    import io

    from alembic import command

    from wishenka.wishlists.migrations import _configured

    config = _configured(f"sqlite+aiosqlite:///{tmp_path / 'unused.sqlite'}")
    output = io.StringIO()
    config.output_buffer = output
    command.upgrade(config, "add_outbox_retention_indexes:head", sql=True)
    sql = output.getvalue().upper()
    assert "FOREIGN_KEYS" in sql
    assert "WL_ITEMS_NEW" in sql
    assert "WL_ITEMS" in sql


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 429, 503])
async def test_http_failure_never_invents_miravia_currency(status: int) -> None:
    result = await preview(URL, {URL: (status, HEADERS, b"unavailable")})
    assert result.is_fallback is True
    assert (result.price, result.currency) == (None, None)
    assert result.store_name == "Miravia"


@pytest.mark.asyncio
@pytest.mark.parametrize("target_suffix", ["", "?sku=blue", "?sku=red&spm=added", "#variant=blue"])
async def test_fresh_redirect_dropping_or_changing_variant_is_rejected(
    target_suffix: str,
) -> None:
    source = URL + "?sku=red"
    target = URL + target_suffix
    result = await preview(
        source, {source: (302, {"location": target}, b""), target: ok(html(offer()))}
    )
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert (result.price, result.currency) == (None, None)


@pytest.mark.asyncio
@pytest.mark.parametrize("target_suffix", ["", "?sku=blue", "?sku=red&spm=added", "#variant=blue"])
async def test_cached_redirect_dropping_or_changing_variant_is_rejected(
    target_suffix: str,
) -> None:
    source = URL + "?sku=red"
    target = URL + target_suffix
    routes = PreviewTransportConfig(default=offline_replay_route({}), mounts={})
    cache = PreviewCache()
    cache.entries[f"{routes.cache_identity}:{source}"] = CacheEntry(
        ExtractedMetadata(title="Other variant", price=12.34, currency="EUR"),
        (source, target),
        10**12,
    )
    result = await ItemPreviewService(routes=routes, cache=cache).fetch_preview(source)
    assert result.is_fallback is True
    assert result.fallback_reason == "redirected_off_product"
    assert (result.price, result.currency) == (None, None)


@pytest.mark.parametrize(
    ("authority", "parser_store"),
    [
        ("miravia.es:8443", "miravia.es"),
        ("user:secret@miravia.es", "miravia.es"),
        ("miravia.es:bad", ""),
    ],
)
def test_port_and_credentials_keep_registry_baseline(authority: str, parser_store: str) -> None:
    path = f"/p/some-product-name-i{PID}.html"
    url = f"https://{authority}{path}?utm_source=x&sku=5"
    assert MarketplaceRegistry.get_rule(url) is None
    assert MarketplaceRegistry.derive_store_name(url) is None
    assert MarketplaceRegistry.clean_url(url) == f"https://{authority}{path}?sku=5"
    assert derive_store_name(url) == parser_store


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("authority", "fallback", "reason", "expected_url", "expected_store"),
    [
        ("miravia.es:8443", False, None, "https://miravia.es:8443", "miravia.es"),
        ("user:secret@miravia.es", True, "ssrf_blocked", "https://miravia.es", "miravia.es"),
        ("miravia.es:bad", True, "invalid_url", None, None),
    ],
)
async def test_port_and_credentials_keep_service_security_baseline(
    authority: str,
    fallback: bool,
    reason: str | None,
    expected_url: str | None,
    expected_store: str | None,
) -> None:
    path = f"/p/some-product-name-i{PID}.html"
    url = f"https://{authority}{path}?utm_source=x&sku=5"
    clean = f"https://{authority}{path}?sku=5"
    result = await preview(url, {clean: ok("<title>Target</title>")})
    assert result.is_fallback is fallback
    assert result.fallback_reason == reason
    assert result.url == (f"{expected_url}{path}?sku=5" if expected_url else None)
    assert result.store_name == expected_store
    assert result.currency == "RUB"
    if not fallback:
        assert result.title == "Target"
    else:
        assert result.title is None


# Independent baseline measurements for architecture assertions 6–8, 12,
# 17–19, 25 and 28. Each item runs even if another assertion is red.
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (f"http://miravia.es{PATH}?utm_source=x", f"http://miravia.es{PATH}"),
        (f"HTTPS://WWW.MIRAVIA.ES{PATH}", f"https://www.miravia.es{PATH}"),
        (f"https://miravia.es{PATH}", f"https://miravia.es{PATH}"),
        (URL, URL),
    ],
)
def test_arch_06_scheme_and_host_preservation(raw: str, expected: str) -> None:
    assert MarketplaceRegistry.clean_url(raw) == expected


@pytest.mark.parametrize("prefix", ["/es", "/es-es", "/p", "/es/p"])
def test_arch_07_regional_path_preserved(prefix: str) -> None:
    url = f"https://miravia.es{prefix}/some-product-name-i{PID}-s{SKU}.html?utm_source=x"
    assert MarketplaceRegistry.clean_url(url) == url.removesuffix("?utm_source=x")


def test_arch_07_distinct_region_paths_stay_distinct() -> None:
    urls = [
        f"https://miravia.es{prefix}/x-i{PID}.html" for prefix in ("/es", "/es-es", "/p", "/es/p")
    ]
    assert len({MarketplaceRegistry.clean_url(url) for url in urls}) == len(urls)


@pytest.mark.parametrize(
    "raw", [URL, URL + "?utm_source=x&sku=red#variant=red", BASE + "/search?q=x"]
)
def test_arch_08_clean_idempotence(raw: str) -> None:
    cleaned = MarketplaceRegistry.clean_url(raw)
    assert MarketplaceRegistry.clean_url(cleaned) == cleaned


def test_arch_08_identity_idempotence() -> None:
    raw = URL + "?utm_source=x&sku=red#variant=red"
    rule = MarketplaceRegistry.get_rule(raw)
    assert isinstance(rule, MiraviaRule)
    assert rule.product_identity(raw) == rule.product_identity(MarketplaceRegistry.clean_url(raw))


def test_arch_12_clean_logging_redacts_secrets(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    raw = URL + "?utm_source=privatevalue&gclid=secrettoken"
    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(raw)
    events = [r for r in caplog.records if getattr(r, "event", None) == "marketplace_url_cleaned"]
    assert len(events) == 1
    assert events[0].__dict__["url_domain"] == "miravia"
    assert set(events[0].__dict__["removed_keys"]) == {"utm_source", "gclid"}
    assert all(
        secret not in str(events[0].__dict__)
        for secret in ("privatevalue", "secrettoken", PID, SKU, "some-product-name")
    )


def test_arch_12_unrecognized_url_does_not_log_cleaning(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    with caplog.at_level(logging.INFO, logger="wishenka.items"):
        MarketplaceRegistry.clean_url(BASE + "/search?utm_source=secret")
    assert not [r for r in caplog.records if getattr(r, "event", None) == "marketplace_url_cleaned"]


def test_arch_17_currency_without_price_is_empty() -> None:
    meta = HtmlMetadataExtractor.extract(html(offer(None, "EUR")), URL)
    assert meta.price is None
    assert meta.currency is None
    assert meta.title == "Test product"
    assert meta.image_url is not None


def test_arch_17_empty_html_retains_store_only() -> None:
    meta = HtmlMetadataExtractor.extract("<html></html>", URL)
    assert meta.price is None and meta.currency is None
    assert meta.store_name == "Miravia"


@pytest.mark.parametrize(
    "raw", ["1.234 €", "12,345 €", "12.345 EUR", "EUR 1.234", "01.234 €", "1 234.567 €", "1.234"]
)
def test_arch_18_ambiguous_raw_prices_are_empty(raw: str) -> None:
    meta = HtmlMetadataExtractor.extract(html(offer(raw)), URL)
    assert meta.price is None and meta.currency is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1,234.56 €", 1234.56),
        ("0,500 €", 0.5),
        ("0.500 €", 0.5),
        ("12,34 €", 12.34),
        ("1.234,56 €", 1234.56),
        ("1 234,56 €", 1234.56),
        ("1234 €", 1234),
        ("1.234.567 €", 1234567),
        ("1,234,567 €", 1234567),
        ("1.2345 €", 1.2345),
    ],
)
def test_arch_18_unambiguous_raw_prices_keep_values(raw: str, expected: float) -> None:
    meta = HtmlMetadataExtractor.extract(html(offer(raw)), URL)
    assert meta.price == expected and meta.currency == "EUR"


def test_arch_18_json_number_keeps_value() -> None:
    meta = HtmlMetadataExtractor.extract(html(offer(1.234)), URL)
    assert meta.price == 1.234 and meta.currency == "EUR"


@pytest.mark.parametrize("site", ["Miravia", "Miravia España", "Other"])
@pytest.mark.parametrize("host", HOSTS)
def test_arch_19_miravia_overrides_site_name(site: str, host: str) -> None:
    url = f"https://{host}{PATH}"
    assert (
        HtmlMetadataExtractor.extract(html(offer(url=url), site_name=site), url).store_name
        == "Miravia"
    )


@pytest.mark.parametrize("host", ["www.ozon.ru", "m.miravia.es"])
def test_arch_19_other_hosts_keep_site_name(host: str) -> None:
    url = f"https://{host}{PATH}"
    assert (
        HtmlMetadataExtractor.extract(html(offer(url=url), site_name="Other"), url).store_name
        == "Other"
    )


@pytest.mark.asyncio
async def test_arch_25_title_without_price_no_currency() -> None:
    result = await preview(
        URL, {URL: ok('<html><meta property="og:title" content="Only title"></html>')}
    )
    assert result.is_fallback is False
    assert result.title == "Only title"
    assert result.price is None and result.currency is None


@pytest.mark.asyncio
async def test_arch_25_empty_body_does_not_raise() -> None:
    result = await preview(URL, {URL: ok("")})
    assert result.price is None and result.currency is None


def test_arch_28_metadata_and_preview_defaults_are_preserved() -> None:
    from wishenka.currency import DEFAULT_CURRENCY
    from wishenka.items.schemas import ItemPreviewDTO

    assert ExtractedMetadata().currency == DEFAULT_CURRENCY
    assert ItemPreviewDTO().currency == DEFAULT_CURRENCY


def test_unrelated_jsonld_offer_does_not_authorize_price() -> None:
    """A separate offer cannot be assumed to belong to the requested product."""
    body = _json_ld_body(_product(), offer("13", "EUR"))
    meta = HtmlMetadataExtractor.extract(body, URL)
    assert (meta.price, meta.currency) == (None, None)


@pytest.mark.parametrize(
    ("raw", "currency"),
    [
        ("12,3456", "EUR"),
        ("12,34 - 99,99 EUR", "EUR"),
        ("10 USD", "EUR"),
        ("10 EUR USD", "EUR"),
        ("10 EUR extra", "EUR"),
    ],
)
@pytest.mark.parametrize("via_service", [False, True])
async def test_bound_offer_rejects_malformed_or_conflicting_amounts(
    raw: str, currency: str, via_service: bool
) -> None:
    body = html(offer(raw, currency))
    result = (
        await preview(URL, {URL: ok(body)})
        if via_service
        else HtmlMetadataExtractor.extract(body, URL)
    )
    assert result.price is None
    assert result.currency is None


@pytest.mark.parametrize("spec_currency", ["EUR", "USD"])
@pytest.mark.parametrize("via_service", [False, True])
async def test_bound_offer_rejects_conflicting_current_price_specification(
    spec_currency: str, via_service: bool
) -> None:
    item = offer("10", "EUR")
    item["priceSpecification"] = {
        "@type": "UnitPriceSpecification",
        "price": "50",
        "priceCurrency": spec_currency,
    }
    body = html(item)
    result = (
        await preview(URL, {URL: ok(body)})
        if via_service
        else HtmlMetadataExtractor.extract(body, URL)
    )
    assert result.price is None
    assert result.currency is None


@pytest.mark.parametrize("via_service", [False, True])
async def test_bound_offer_accepts_matching_current_and_ignores_list_price(
    via_service: bool,
) -> None:
    item = offer("10", "EUR")
    item["priceSpecification"] = [
        {"@type": "UnitPriceSpecification", "price": "10"},
        {
            "@type": "UnitPriceSpecification",
            "price": "50",
            "priceCurrency": "USD",
            "priceType": "https://schema.org/ListPrice",
        },
    ]
    body = html(item)
    result = (
        await preview(URL, {URL: ok(body)})
        if via_service
        else HtmlMetadataExtractor.extract(body, URL)
    )
    assert result.price == 10
    assert result.currency == "EUR"


async def test_miravia_observability_logs_structured_events(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        cleaned = MarketplaceRegistry.clean_url(f"{URL}?utm_source=test&fbclid=abc")
        assert cleaned == URL
        HtmlMetadataExtractor.extract(html(offer("10", "EUR", url=URL + "?v=1")), URL)
        redirected = f"{BASE}/p/renamed-slug-i{PID}-s{SKU}.html"
        await preview(
            URL,
            {
                URL: (302, {"location": redirected}, b""),
                redirected: ok(html(offer("10", "EUR", url=redirected))),
            },
        )

    events = [getattr(record, "event", None) for record in caplog.records]
    assert "marketplace_url_cleaned" in events
    assert "bound_offer_price_dropped" in events
    assert "bound_offer_price_cleared" in events
