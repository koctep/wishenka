"""Repro for WISHENKA-286: link domain parsing and URL credential redaction.

All credentials are fake markers. Nothing reaches the network: DNS resolution is
forbidden for every test, and page fetches are either blocked before DNS or stubbed.
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.test_bot_capture_repro import _setup
from wishenka.auth.models import AuthenticatedUser
from wishenka.auth.session import SessionTokenService
from wishenka.config import Settings
from wishenka.items import marketplaces, parser
from wishenka.items.classifier import UniversalInputClassifier
from wishenka.items.fetcher import UrlMetadataService
from wishenka.items.marketplaces import MarketplaceRegistry
from wishenka.items.schemas import ItemPreviewDTO
from wishenka.items.service import ItemPreviewService
from wishenka.web.app import create_app

pytestmark = pytest.mark.timeout(30)

USER = "alice-secret-user"
PASSWORD = "SECRETPW987"
HEAD = "secretpw-head"
TAIL = "secretpw-tail"
MARKERS = (USER, PASSWORD, HEAD, TAIL)

# Links cut by the classifier in the middle of the credentials.
TRUNCATED_LINKS = [
    f"https://{USER}:{HEAD} {TAIL}@host.invalid/x",
    f"https://{USER}:12 {TAIL}@host.invalid",
    f"https://{USER}:1234 @host.invalid/x",
    f"https://{USER}'{TAIL}@host.invalid",
    f'https://{USER}"{TAIL}@host.invalid',
    f"https://{USER}<{TAIL}@host.invalid",
    f"https://{USER}>{TAIL}@host.invalid",
    f'https://{USER}:{HEAD}"{TAIL} word@host.invalid',
]

UNCLEANABLE_LINKS = [
    f"https://{USER}:{PASSWORD}/w@host.invalid",
    f"https://{USER}:{PASSWORD}@/x",
]

TRUNCATED_PREVIEW_LINKS = [
    f"https://{USER}:{HEAD} {TAIL}@host.invalid/x",
    f"https://{USER}:12 {TAIL}@host.invalid/x",
    f"https://{USER}:1234 @host.invalid/x",
    f"https://{USER}'{TAIL}@host.invalid/x",
]


@pytest.fixture(autouse=True)
def dns_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Forbid DNS resolution and record any attempt."""
    calls: list[str] = []

    def refuse(host: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append(str(host))
        raise socket.gaierror("DNS is disabled in this test")

    async def refuse_async(self: Any, host: Any, *args: Any, **kwargs: Any) -> Any:
        return refuse(host)

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", refuse_async)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    return calls


def _stub_fetch(monkeypatch: pytest.MonkeyPatch, error: Exception | None = None) -> list[str]:
    """Replace the page fetch with a spy that returns a page or raises ``error``."""
    fetched: list[str] = []

    async def fake_fetch(
        self: UrlMetadataService, url: str, *args: Any, **kwargs: Any
    ) -> tuple[str, str]:
        fetched.append(url)
        if error is not None:
            raise error
        return "<html><head><title>Lamp</title></head></html>", url

    monkeypatch.setattr(UrlMetadataService, "_fetch_html", fake_fetch)
    return fetched


def _assert_no_markers(records: list[logging.LogRecord]) -> None:
    """No log record, whatever its event, may carry a username or password marker."""
    leaks = sorted(
        {
            f"{getattr(record, 'event', record.name)}: {marker}"
            for record in records
            for marker in MARKERS
            if marker.lower() in f"{record.getMessage()} {record.__dict__}".lower()
        }
    )
    assert not leaks, f"credentials leaked into logs: {leaks}"


def _events(records: list[logging.LogRecord], event: str) -> list[logging.LogRecord]:
    return [record for record in records if getattr(record, "event", None) == event]


# --- extract_domain ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"https://{USER}:{PASSWORD}@shop.example.com/item", "shop.example.com"),
        (f"https://{USER}@shop.example.com/item", "shop.example.com"),
        (f"https://:{PASSWORD}@shop.example.com/item", "shop.example.com"),
        (f"HTTPS://{USER}:{PASSWORD}@WWW.Shop.Example.COM:8443/item", "shop.example.com"),
        ("https://WWW.Shop.Example.COM:8443/item", "shop.example.com"),
        ("https://[::1]:8080/item", "::1"),
        ("https://[::1]/item", "::1"),
        (f"https://{USER}:{PASSWORD}@[::1]:8080/item", "::1"),
    ],
)
def test_extract_domain_returns_host_only(url: str, expected: str) -> None:
    assert parser.extract_domain(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://u:p@/x",
        "https://u:p/w@host.invalid",
        "https://user:pa",
        "https://[::1",
    ],
)
def test_extract_domain_returns_none_for_malformed_link(url: str) -> None:
    assert parser.extract_domain(url) is None


# --- classifier -------------------------------------------------------------------------------


@pytest.mark.parametrize("raw", TRUNCATED_LINKS)
def test_classify_flags_truncated_credential_link(
    raw: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        result = UniversalInputClassifier.classify(raw)

    assert result.residual_text is None
    (record,) = _events(caplog.records, "input_classified")
    assert record.__dict__["url_domain"] is None
    assert result.url_truncated is True
    _assert_no_markers(caplog.records)


@pytest.mark.parametrize(
    ("raw", "residual"),
    [
        ("https://shop.ru почта: vasya@mail.ru", "почта: vasya@mail.ru"),
        (
            "https://www.ozon.ru Подарок: кружка, пиши me@mail.ru",
            "Подарок: кружка, пиши me@mail.ru",
        ),
        ("https://shop.ru Для мамы: пиши на anna@mail.ru", "Для мамы: пиши на anna@mail.ru"),
        ("https://localhost:8000 a:b@c", "a:b@c"),
        ("https://shop.ru подарок для @vasya", "подарок для @vasya"),
        ("https://shop.ru: пиши me@mail.ru", "пиши me@mail.ru"),
        ("(https://shop.ru:443), пиши me@mail.ru", "( пиши me@mail.ru"),
        ("https://[::1] a@b.ru", "a@b.ru"),
        ("<https://shop.ru> почта vasya@mail.ru", "< > почта vasya@mail.ru"),
    ],
)
def test_classify_keeps_ordinary_link_text(raw: str, residual: str) -> None:
    """Regression guard: green before and after the fix."""
    result = UniversalInputClassifier.classify(raw)

    assert result.residual_text == residual
    assert result.url_truncated is False


# --- store name and URL cleaning --------------------------------------------------------------


@pytest.mark.parametrize(
    "derive",
    [parser.derive_store_name, MarketplaceRegistry.derive_store_name],
    ids=["parser", "registry"],
)
def test_userinfo_cannot_impersonate_marketplace(derive: Any) -> None:
    assert derive("https://ozon.ru:x@evil.example.com/") != "Ozon"


@pytest.mark.parametrize(
    "derive",
    [parser.derive_store_name, MarketplaceRegistry.derive_store_name],
    ids=["parser", "registry"],
)
def test_hostless_link_has_no_store(derive: Any, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        name = derive(f"https://{USER}:{PASSWORD}@/x.ozon.ru")

    assert not name
    _assert_no_markers(caplog.records)


@pytest.mark.parametrize(
    "url",
    [
        f"https://{USER}:{PASSWORD}@shop.example.com/item",
        f"https://{USER}@shop.example.com/item",
    ],
)
def test_store_name_has_no_credentials(url: str) -> None:
    assert parser.derive_store_name(url) == "shop.example.com"


def test_clean_url_does_not_log_credentials_of_hostless_link(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        marketplaces.clean_url(f"https://{USER}:{PASSWORD}@/x?utm_source=a")

    _assert_no_markers(caplog.records)
    (record,) = _events(caplog.records, "marketplace_url_cleaned")
    assert record.__dict__["url_domain"] is None


async def test_fetch_and_extract_does_not_quote_password_of_malformed_link(
    caplog: pytest.LogCaptureFixture, dns_calls: list[str]
) -> None:
    with caplog.at_level(logging.DEBUG):
        metadata = await UrlMetadataService().fetch_and_extract(
            f"https://{USER}:{PASSWORD}/w@host.invalid"
        )

    assert not dns_calls
    _assert_no_markers(caplog.records)
    assert metadata.store_name is None
    assert _events(caplog.records, "fetch_and_extract_fallback")


# --- fetch_preview ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "clean", "domain"),
    [
        (
            f"https://{USER}:{PASSWORD}@shop.example.com/item",
            "https://shop.example.com/item",
            "shop.example.com",
        ),
        (
            f"https://{USER}@shop.example.com/item",
            "https://shop.example.com/item",
            "shop.example.com",
        ),
        ("https://[::1]:8080/item", "https://[::1]:8080/item", "::1"),
    ],
    ids=["user-password", "user-only", "ipv6"],
)
async def test_blocked_preview_is_credential_free(
    raw: str,
    clean: str,
    domain: str,
    caplog: pytest.LogCaptureFixture,
    dns_calls: list[str],
) -> None:
    with caplog.at_level(logging.DEBUG):
        preview = await ItemPreviewService().fetch_preview(raw)

    assert not dns_calls
    assert preview.is_fallback is True
    assert preview.fallback_reason == "ssrf_blocked"
    assert preview.url == clean
    assert preview.store_name == domain
    (blocked,) = _events(caplog.records, "item_preview_ssrf_blocked")
    assert blocked.__dict__["url_domain"] == domain
    _assert_no_markers(caplog.records)


@pytest.mark.parametrize(
    "error",
    [None, httpx.ConnectTimeout("timed out"), httpx.ConnectError("refused")],
    ids=["success", "timeout", "network-error"],
)
async def test_every_preview_outcome_returns_clean_url(
    error: Exception | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = f"https://{USER}:{PASSWORD}@shop.example.com/item"
    fetched = _stub_fetch(monkeypatch, error)

    preview = await ItemPreviewService().fetch_preview(raw)

    # The fetch still receives the original link, so the SSRF credential ban applies to it.
    assert fetched == [raw]
    assert preview.url == "https://shop.example.com/item"
    assert preview.store_name == "shop.example.com"


@pytest.mark.parametrize("raw", UNCLEANABLE_LINKS + TRUNCATED_PREVIEW_LINKS)
async def test_uncleanable_link_is_rejected_before_fetch(
    raw: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    fetched = _stub_fetch(monkeypatch, httpx.ConnectError("refused"))

    with caplog.at_level(logging.DEBUG):
        preview = await ItemPreviewService().fetch_preview(raw)

    assert preview.url is None
    assert preview.store_name is None
    assert preview.is_fallback is True
    assert preview.fallback_reason == "invalid_url"
    assert not fetched
    if raw in TRUNCATED_PREVIEW_LINKS:
        assert preview.title is None
    (record,) = _events(caplog.records, "item_preview_invalid_url")
    assert record.levelno == logging.WARNING
    _assert_no_markers(caplog.records)


@pytest.mark.parametrize(
    "raw",
    [
        f"https://{USER}:{PASSWORD}@shop.example.com/item",
        f"https://{USER}@shop.example.com/item",
        f"https://:{PASSWORD}@shop.example.com/item",
        *UNCLEANABLE_LINKS,
        *TRUNCATED_LINKS,
    ],
)
async def test_preview_never_logs_credentials(
    raw: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Every record at DEBUG is checked; no event is excluded."""
    # Credential links that reach the real fetch are blocked before DNS; keep it real
    # for well-formed ones and stub it for the rest.
    if "@shop.example.com" not in raw:
        _stub_fetch(monkeypatch, httpx.ConnectError("refused"))

    with caplog.at_level(logging.DEBUG):
        await ItemPreviewService().fetch_preview(raw)

    assert _events(caplog.records, "input_classified")
    _assert_no_markers(caplog.records)


# --- consumers of the residual text and the web preview event ---------------------------------


async def test_bot_draft_title_has_no_truncated_tail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    harness, store, users, _, preview = await _setup(tmp_path, monkeypatch)
    preview.preview.return_value = ItemPreviewDTO()
    try:
        await harness.text(f"https://{USER}:{HEAD} {TAIL}@host.invalid/x")

        async def read(conn: Any) -> str:
            result = await conn.execute(text("SELECT data FROM bot_drafts WHERE state='active'"))
            return str(result.scalar_one())

        draft = json.loads(await store.transaction(read))
        assert TAIL not in draft["title"]
    finally:
        await harness.bot.session.close()
        await users.engine.dispose()
        await store.engine.dispose()


WebContext = tuple[TestClient, dict[str, str], int]


@pytest.fixture
def web(tmp_path: Path) -> Iterator[WebContext]:
    """Application with one wishlist and headers of its owner."""
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'url_credentials.db'}",
        secret_key="url-credentials-test-secret",
    )
    app = create_app(settings)
    token = SessionTokenService(settings.secret_key).create_token(101, "Alice")
    headers = {"Authorization": f"Bearer {token}", "HX-Request": "true"}
    owner = AuthenticatedUser(telegram_id=101, first_name="Alice", auth_method="session_token")
    with TestClient(app) as client:
        wishlist = asyncio.run(app.state.domain_service.create_wishlist(owner=owner, title="List"))
        yield client, headers, wishlist.id


def test_details_form_title_has_no_truncated_tail(web: WebContext) -> None:
    client, headers, wishlist_id = web

    response = client.get(
        f"/web/wishlists/{wishlist_id}/items/new",
        params={"raw_input": f"https://{USER}:{HEAD} {TAIL}@host.invalid/x"},
        headers=headers,
    )

    assert response.status_code == 200
    assert TAIL not in response.text


@pytest.mark.parametrize(
    ("raw", "domain"),
    [
        (f"https://{USER}:{PASSWORD}@shop.example.com/item", "shop.example.com"),
        (f"https://{USER}:12 {TAIL}@host.invalid", None),
    ],
    ids=["credentials", "truncated"],
)
def test_web_preview_event_has_no_credentials(
    raw: str,
    domain: str | None,
    web: WebContext,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, headers, wishlist_id = web
    if domain is None:
        _stub_fetch(monkeypatch, httpx.ConnectError("refused"))

    with caplog.at_level(logging.DEBUG):
        response = client.post(
            f"/web/wishlists/{wishlist_id}/items/preview",
            data={"raw_input": raw},
            headers=headers,
        )

    assert response.status_code == 200
    (record,) = _events(caplog.records, "ui_item_quick_add_preview")
    assert record.__dict__["domain"] == domain
    _assert_no_markers(caplog.records)


def _stored_items(tmp_path: Path) -> list[tuple[str, str | None]]:
    with closing(sqlite3.connect(tmp_path / "url_credentials.db")) as conn:
        return conn.execute("SELECT title, link FROM wl_items").fetchall()


@pytest.mark.parametrize("fields", [{}, {"title": ""}], ids=["no-card", "empty-card-title"])
@pytest.mark.parametrize("raw", TRUNCATED_LINKS)
def test_quick_add_never_stores_truncated_input_as_title(
    raw: str,
    fields: dict[str, str],
    web: WebContext,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, headers, wishlist_id = web

    with caplog.at_level(logging.DEBUG):
        response = client.post(
            f"/web/wishlists/{wishlist_id}/items/quick",
            data={"raw_input": raw, **fields},
            headers=headers,
        )

    assert _stored_items(tmp_path) == []
    assert response.status_code == 400
    assert "Wish title cannot be empty" in response.text
    # The input is not reset, so the typed text stays in the form.
    assert "quick-add-input" not in response.text
    _assert_no_markers(caplog.records)


def test_quick_add_saves_typed_title_for_truncated_input(web: WebContext, tmp_path: Path) -> None:
    client, headers, wishlist_id = web

    response = client.post(
        f"/web/wishlists/{wishlist_id}/items/quick",
        data={"raw_input": TRUNCATED_LINKS[0], "title": "Lamp"},
        headers=headers,
    )

    assert response.status_code == 201
    assert _stored_items(tmp_path) == [("Lamp", None)]
