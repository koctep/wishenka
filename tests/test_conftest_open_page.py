"""Unit tests for ``tests.conftest._open_page`` auth and language header behavior."""

from __future__ import annotations

from typing import Any, cast

import pytest

from tests.browser_cdp import CdpBrowser, CdpPage
from tests.conftest import _open_page

pytestmark = pytest.mark.timeout(10)

TEST_URL = "http://127.0.0.1:8000/web/wishlists/1"
VIEWPORT = (412, 800)


class _FakeCdpPage:
    """In-memory ``CdpPage`` stub recording cookies, CDP commands, and navigation."""

    def __init__(self) -> None:
        self.cookies: list[tuple[str, str, str]] = []
        self.sent_commands: list[tuple[str, dict[str, Any]]] = []
        self.navigated_urls: list[str] = []

    def _send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.sent_commands.append((method, params or {}))
        return {}

    def set_extra_headers(self, headers: dict[str, str]) -> None:
        self._send("Network.enable")
        self._send("Network.setExtraHTTPHeaders", {"headers": headers})

    def set_bearer(self, token: str, *, accept_language: str | None = None) -> None:
        headers = {"Authorization": f"Bearer {token}"}
        if accept_language:
            headers["Accept-Language"] = accept_language
        self.set_extra_headers(headers)

    def set_cookie(self, name: str, value: str, url: str) -> None:
        self.cookies.append((name, value, url))

    def navigate(self, url: str) -> None:
        self.navigated_urls.append(url)

    def extra_headers_calls(self) -> list[dict[str, str]]:
        return [
            cast(dict[str, str], params["headers"])
            for method, params in self.sent_commands
            if method == "Network.setExtraHTTPHeaders"
        ]


class _FakeCdpBrowser:
    """In-memory ``CdpBrowser`` stub returning ``_FakeCdpPage`` instances."""

    def __init__(self) -> None:
        self.alive_checked = False
        self.pages_created: list[_FakeCdpPage] = []

    def ensure_alive(self) -> None:
        self.alive_checked = True

    def new_page(self, viewport: tuple[int, int], *, use_real_htmx: bool = False) -> _FakeCdpPage:
        del viewport, use_real_htmx
        page = _FakeCdpPage()
        self.pages_created.append(page)
        return page


def _call_open_page(
    *,
    token: str | None = "tok",
    accept_language: str | None = None,
    auth_mode: str = "cookie",
) -> _FakeCdpPage:
    browser = _FakeCdpBrowser()
    pages: list[CdpPage] = []
    page = _open_page(
        cast(CdpBrowser, browser),
        pages,
        TEST_URL,
        token,
        VIEWPORT,
        accept_language=accept_language,
        auth_mode=cast(Any, auth_mode),
    )
    assert browser.alive_checked is True
    assert pages == [page]
    fake_page = cast(_FakeCdpPage, page)
    assert fake_page.navigated_urls == [TEST_URL]
    return fake_page


def test_open_page_cookie_mode_forwards_accept_language() -> None:
    page = _call_open_page(accept_language="ru", auth_mode="cookie")

    assert page.extra_headers_calls() == [{"Accept-Language": "ru"}]


def test_open_page_cookie_mode_uses_settings_session_cookie_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WISHENKA_SESSION_COOKIE_NAME", "custom_wishenka_session")

    page = _call_open_page(auth_mode="cookie")

    assert page.cookies == [("custom_wishenka_session", "tok", TEST_URL)]


def test_open_page_cookie_mode_without_accept_language_skips_extra_headers() -> None:
    page = _call_open_page(accept_language=None, auth_mode="cookie")

    assert page.extra_headers_calls() == []


def test_open_page_bearer_mode_forwards_authorization_and_accept_language() -> None:
    page = _call_open_page(accept_language="en", auth_mode="bearer")

    assert page.extra_headers_calls() == [{"Authorization": "Bearer tok", "Accept-Language": "en"}]


def test_open_page_anonymous_forwards_accept_language() -> None:
    page = _call_open_page(token=None, accept_language="ru", auth_mode="bearer")

    assert page.extra_headers_calls() == [{"Accept-Language": "ru"}]
