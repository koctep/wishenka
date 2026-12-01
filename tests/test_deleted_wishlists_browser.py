"""Failing browser repro for WISHENKA-203: deleted wishlists error handling & UI tests.

Spec: ``ai-tasks/WISHENKA-203/20-architecture.md`` ("Mandatory — Failing Repro").
Covers in Russian and English:
1. Load failure (500 / network error) on ``GET /api/wishlists/deleted`` renders ``.deleted-section``
   with ``.deleted-error[role="alert"]`` and ``.deleted-retry`` while keeping active/collab/
   favorites sections intact; retrying in ``hold`` mode sets ``disabled`` and ``aria-busy="true"``,
   then recovers to ``.deleted-wishlist-card`` (or removes ``.deleted-section`` when empty).
2. Restore button pending/disabled state during ``hold``, ``500`` error recovery (re-enables button
   and keeps card for retry), and successful ``real`` restore.
3. ``410 Gone`` on ``POST /api/wishlists/{id}/restore-deleted`` shows the expired status message
   and refreshes home to remove the expired card.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from tests.browser_cdp import CdpBrowser, CdpPage
from tests.browser_helpers import scroll_to
from tests.browser_screens import api, open_miniapp, provision_user
from tests.conftest import OWNER_TELEGRAM_ID, BrowserServer
from wishenka.i18n import CATALOG, SupportedLocale, t

pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]

LOCALES: list[SupportedLocale] = ["en", "ru"]
DELETED_SECTION = ".deleted-section"
DELETED_ERROR = ".deleted-error[role='alert']"
DELETED_RETRY = ".deleted-retry"
DELETED_CARD = ".deleted-wishlist-card"
RESTORE_BTN = ".wishlist-card-restore"

FETCH_WRAPPER_PRELOAD = """(() => {
  const real = window.fetch.bind(window);
  window.__dw = {
    listMode: 'real',
    restoreMode: 'real',
    listCalls: 0,
    restoreCalls: 0,
    releaseList: null,
    releaseRestore: null,
  };
  const jsonResp = (body, status) => new Response(JSON.stringify(body), {
    status,
    headers: {'content-type': 'application/json'},
  });
  window.fetch = async (input, options = {}) => {
    const url = new URL(typeof input === 'string' ? input : input.url, location.href);
    const method = (options.method || 'GET').toUpperCase();
    const dw = window.__dw;
    if (url.pathname === '/api/wishlists/deleted' && method === 'GET') {
      dw.listCalls += 1;
      if (dw.listMode === 'hold') {
        await new Promise(resolve => { dw.releaseList = resolve; });
      }
      if (dw.listMode === 'reject') throw new TypeError('network down');
      if (dw.listMode === '500') return jsonResp({detail: 'boom'}, 500);
    }
    if (/^\\/api\\/wishlists\\/\\d+\\/restore-deleted$/.test(url.pathname) && method === 'POST') {
      dw.restoreCalls += 1;
      if (dw.restoreMode === 'hold') {
        await new Promise(resolve => { dw.releaseRestore = resolve; });
      }
      if (dw.restoreMode === '500') return jsonResp({detail: 'boom'}, 500);
      if (dw.restoreMode === '410') return jsonResp({detail: 'expired'}, 410);
    }
    return real(input, options);
  };
})();"""


def _catalog_text(locale: SupportedLocale, key: str) -> str:
    """Return localized string or a clear marker if Step 4 has not added the key yet."""
    return CATALOG[locale].get(key, f"<missing catalog key {key}>")


def _seed_deleted_wishlist(server: BrowserServer, name: str) -> int:
    """Create and soft-delete a wishlist via REST API, asserting it appears in deleted list."""
    created = api(server, server.owner_token, "POST", "/api/wishlists", json={"name": name})
    wishlist_id = int(created["id"])
    api(server, server.owner_token, "DELETE", f"/api/wishlists/{wishlist_id}")
    deleted = api(server, server.owner_token, "GET", "/api/wishlists/deleted")
    assert any(int(entry["id"]) == wishlist_id for entry in deleted)
    return wishlist_id


def _open_home_with_wrapper(
    browser: CdpBrowser,
    pages: list[CdpPage],
    server: BrowserServer,
    locale: SupportedLocale,
    *,
    list_mode: str = "real",
    restore_mode: str = "real",
) -> CdpPage:
    """Provision owner, open Mini App home with fetch wrapper configured before boot."""
    provision_user(server, server.owner_token, OWNER_TELEGRAM_ID, "Owner", locale)
    preload = (
        FETCH_WRAPPER_PRELOAD
        + f"\nwindow.__dw.listMode = {json.dumps(list_mode)};"
        + f"\nwindow.__dw.restoreMode = {json.dumps(restore_mode)};"
    )
    return open_miniapp(
        browser,
        pages,
        server,
        server.owner_token,
        locale,
        preload_script=preload,
    )


def _status(page: CdpPage) -> dict[str, Any]:
    result: dict[str, Any] = page.evaluate(
        """(() => {
          const s = document.getElementById('status');
          return {text: s ? s.innerText : '', kind: s ? s.getAttribute('data-kind') : null};
        })()"""
    )
    return result


def _assert_disabled_look(page: CdpPage, selector: str) -> None:
    """A disabled deleted-section button must use the shared disabled colours."""
    style = page.evaluate(
        f"""(() => {{
          const s = getComputedStyle(document.querySelector({json.dumps(selector)}));
          return [s.backgroundColor, s.borderTopColor, s.color];
        }})()"""
    )
    assert style == ["rgb(236, 230, 233)", "rgb(167, 151, 158)", "rgb(93, 80, 86)"]


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize("failure_mode", ["500", "reject"])
def test_deleted_load_failure_shows_error_and_recovers_on_retry(
    locale: SupportedLocale,
    failure_mode: str,
    chromium_browser: CdpBrowser,
    wishlist_server: BrowserServer,
    _browser_pages: list[CdpPage],
) -> None:
    """Load failure renders inline alert + retry without breaking main home sections."""
    active_name = "Active List"
    deleted_name = "Deleted List"
    api(
        wishlist_server,
        wishlist_server.owner_token,
        "POST",
        "/api/wishlists",
        json={"name": active_name},
    )
    _seed_deleted_wishlist(wishlist_server, deleted_name)

    page = _open_home_with_wrapper(
        chromium_browser,
        _browser_pages,
        wishlist_server,
        locale,
        list_mode=failure_mode,
    )

    # Main sections remain intact while deleted section shows error + retry.
    state = page.evaluate(
        f"""(() => {{
          const activeTitles = Array.from(
            document.querySelectorAll('.wishlist-section--owned .wishlist-card-title'),
            el => el.innerText.trim()
          );
          const section = document.querySelector({json.dumps(DELETED_SECTION)});
          const err = section?.querySelector({json.dumps(DELETED_ERROR)});
          const retry = section?.querySelector({json.dumps(DELETED_RETRY)});
          return {{
            activeTitles,
            hasSection: !!section,
            errorText: err ? err.innerText.trim() : null,
            hasRetry: !!retry,
            retryText: retry ? retry.innerText.trim() : null,
          }};
        }})()"""
    )
    assert active_name in state["activeTitles"]
    assert state["hasSection"], f"expected {DELETED_SECTION} on load failure\n{page.snapshot()}"
    assert state["errorText"], f"expected {DELETED_ERROR} on load failure\n{page.snapshot()}"
    assert state["errorText"] == _catalog_text(locale, "miniapp.deleted.load_failed")
    assert state["hasRetry"], f"expected {DELETED_RETRY} on load failure\n{page.snapshot()}"
    assert state["retryText"] == _catalog_text(locale, "miniapp.deleted.retry")

    # Retry in hold mode: button becomes disabled + aria-busy="true", then recovers to cards.
    page.evaluate("window.__dw.listMode = 'hold';")
    scroll_to(page, DELETED_RETRY)
    page.click(DELETED_RETRY)
    page.wait_for(
        "retry button held in pending state",
        f"(() => {{ const b = document.querySelector({json.dumps(DELETED_RETRY)}); "
        "return !!b && b.disabled === true && b.getAttribute('aria-busy') === 'true' "
        "&& typeof window.__dw.releaseList === 'function'; })()",
    )
    assert _status(page) == {
        "text": _catalog_text(locale, "miniapp.deleted.retrying"),
        "kind": "pending",
    }
    _assert_disabled_look(page, DELETED_RETRY)

    page.evaluate("window.__dw.listMode = 'real'; window.__dw.releaseList();")
    page.wait_for(
        "deleted wishlist card rendered after retry",
        f"document.querySelectorAll({json.dumps(DELETED_CARD)}).length === 1 "
        f"&& !document.querySelector({json.dumps(DELETED_ERROR)})",
    )
    card_title = page.evaluate(
        f"document.querySelector({json.dumps(DELETED_CARD)} + ' .wishlist-card-title')"
        "?.innerText.trim()"
    )
    assert card_title == deleted_name
    assert _status(page) == {"text": "", "kind": None}


@pytest.mark.parametrize("locale", LOCALES)
def test_deleted_load_failure_hides_section_after_retry_when_empty(
    locale: SupportedLocale,
    chromium_browser: CdpBrowser,
    wishlist_server: BrowserServer,
    _browser_pages: list[CdpPage],
) -> None:
    """When retry succeeds with zero deleted wishlists, the error section is removed."""
    page = _open_home_with_wrapper(
        chromium_browser,
        _browser_pages,
        wishlist_server,
        locale,
        list_mode="500",
    )
    page.wait_for(
        "deleted error state rendered",
        f"!!document.querySelector({json.dumps(DELETED_ERROR)}) "
        f"&& !!document.querySelector({json.dumps(DELETED_RETRY)})",
    )

    page.evaluate("window.__dw.listMode = 'real';")
    scroll_to(page, DELETED_RETRY)
    page.click(DELETED_RETRY)
    page.wait_for(
        "deleted section removed when empty after retry",
        f"!document.querySelector({json.dumps(DELETED_SECTION)})",
    )
    assert _status(page) == {"text": "", "kind": None}


@pytest.mark.parametrize("locale", LOCALES)
def test_deleted_retry_failing_again_keeps_error_state_usable(
    locale: SupportedLocale,
    chromium_browser: CdpBrowser,
    wishlist_server: BrowserServer,
    _browser_pages: list[CdpPage],
) -> None:
    """A failed retry clears the pending status and leaves a working retry button."""
    page = _open_home_with_wrapper(
        chromium_browser,
        _browser_pages,
        wishlist_server,
        locale,
        list_mode="500",
    )
    page.wait_for(
        "deleted error state rendered",
        f"!!document.querySelector({json.dumps(DELETED_RETRY)})",
    )

    for attempt in (2, 3):
        scroll_to(page, DELETED_RETRY)
        page.click(DELETED_RETRY)
        page.wait_for(
            f"error state restored after list call {attempt}",
            f"(() => {{ const b = document.querySelector({json.dumps(DELETED_RETRY)}); "
            f"return window.__dw.listCalls === {attempt} && !!b && b.disabled === false "
            f"&& !!document.querySelector({json.dumps(DELETED_ERROR)}) "
            "&& document.getElementById('status').textContent === ''; })()",
        )
        assert _status(page) == {"text": "", "kind": None}


@pytest.mark.parametrize("locale", LOCALES)
def test_restore_button_disables_while_pending_recovers_on_500_and_succeeds(
    locale: SupportedLocale,
    chromium_browser: CdpBrowser,
    wishlist_server: BrowserServer,
    _browser_pages: list[CdpPage],
) -> None:
    """Restore button locks during request, unlocks on 500 with error, and succeeds on retry."""
    deleted_name = "Recoverable List"
    _seed_deleted_wishlist(wishlist_server, deleted_name)

    page = _open_home_with_wrapper(
        chromium_browser,
        _browser_pages,
        wishlist_server,
        locale,
        restore_mode="hold",
    )
    page.wait_for(
        "deleted card rendered",
        f"document.querySelectorAll({json.dumps(DELETED_CARD)}).length === 1",
    )

    scroll_to(page, RESTORE_BTN)
    page.click(RESTORE_BTN)
    page.wait_for(
        "restore button held in pending state",
        f"(() => {{ const b = document.querySelector({json.dumps(RESTORE_BTN)}); "
        "return !!b && b.disabled === true && b.getAttribute('aria-busy') === 'true' "
        "&& typeof window.__dw.releaseRestore === 'function'; })()",
    )
    assert _status(page) == {
        "text": t("miniapp.deleted.restoring", locale),
        "kind": "pending",
    }
    _assert_disabled_look(page, RESTORE_BTN)
    # Clicking again while pending must not issue a second POST.
    page.evaluate(f"document.querySelector({json.dumps(RESTORE_BTN)}).click();")
    assert page.evaluate("window.__dw.restoreCalls") == 1

    # Switch to 500 and release: status shows error, button is re-enabled, card stays for retry.
    page.evaluate("window.__dw.restoreMode = '500'; window.__dw.releaseRestore();")
    page.wait_for(
        "restore failed status shown and button re-enabled",
        f"(() => {{ const b = document.querySelector({json.dumps(RESTORE_BTN)}); "
        "const s = document.getElementById('status'); "
        "return !!b && b.disabled === false && !b.getAttribute('aria-busy') "
        "&& s?.getAttribute('data-kind') === 'error'; })()",
    )
    assert _status(page)["text"] == t("miniapp.deleted.restore_failed", locale)
    assert page.evaluate(f"document.querySelectorAll({json.dumps(DELETED_CARD)}).length") == 1

    # Now succeed with real backend.
    page.evaluate("window.__dw.restoreMode = 'real';")
    page.click(RESTORE_BTN)
    page.wait_for(
        "wishlist restored and removed from deleted section",
        f"!document.querySelector({json.dumps(DELETED_SECTION)}) "
        "&& document.getElementById('status')?.getAttribute('data-kind') === 'success'",
    )
    assert _status(page)["text"] == t("miniapp.deleted.restored", locale)
    active_titles = page.evaluate(
        "Array.from(document.querySelectorAll('.wishlist-section--owned .wishlist-card-title'), "
        "el => el.innerText.trim())"
    )
    assert deleted_name in active_titles


@pytest.mark.parametrize("locale", LOCALES)
def test_restore_410_gone_shows_expired_and_refreshes_deleted_section(
    locale: SupportedLocale,
    chromium_browser: CdpBrowser,
    wishlist_server: BrowserServer,
    _browser_pages: list[CdpPage],
) -> None:
    """410 Gone on restore shows expired error and refreshes home to drop the expired card."""
    wishlist_id = _seed_deleted_wishlist(wishlist_server, "Expired List")

    page = _open_home_with_wrapper(
        chromium_browser,
        _browser_pages,
        wishlist_server,
        locale,
        restore_mode="410",
    )
    page.wait_for(
        "deleted card rendered",
        f"document.querySelectorAll({json.dumps(DELETED_CARD)}).length === 1",
    )

    # Simulate backend expiration by deleting/purging or returning empty on next list fetch.
    # Restore on backend first so real GET /api/wishlists/deleted no longer returns this list,
    # mirroring true 410 expiration when showHome() refreshes.
    api(
        wishlist_server,
        wishlist_server.owner_token,
        "POST",
        f"/api/wishlists/{wishlist_id}/restore-deleted",
    )

    scroll_to(page, RESTORE_BTN)
    page.click(RESTORE_BTN)
    page.wait_for(
        "410 expired status and refreshed deleted section",
        f"!document.querySelector({json.dumps(DELETED_SECTION)}) "
        "&& document.getElementById('status')?.getAttribute('data-kind') === 'error'",
    )
    assert _status(page)["text"] == t("miniapp.deleted.expired", locale)
