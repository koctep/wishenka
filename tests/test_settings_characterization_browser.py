"""Characterization of the settings page behaviour (WISHENKA-300).

These tests pin what ``settings.js`` does today: messages, element states, retry actions and the
exact order of ``/api/profile/*`` requests. The network is controlled by replacing
``window.fetch`` on the opened page.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

from tests.browser_cdp import CdpBrowser, CdpPage
from tests.browser_helpers import Seeded
from tests.conftest import OWNER_TELEGRAM_ID, BrowserServer
from tests.test_home_overview_browser import _set_user_locale
from tests.test_personal_settings_browser import _api, _click, _open, _retry
from wishenka.i18n import t

pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]

PREFS = "/api/profile/preferences"
GLOBAL = "/api/profile/notifications/global"
BIRTHDATE = "/api/profile/birthdate"
LOCALE = "/api/profile/locale"
PREVIEW = "/api/profile/deletion-preview"
DELETE = "/api/profile/delete"

G_FB = "global-notifications-feedback"
W_FB = "wishlist-notifications-feedback"
B_FB = "birthdate-feedback"
L_FB = "locale-feedback"
D_FB = "delete-account-feedback"

TOGGLE = 'input[data-global-category="reminders"]'
OTHER_TOGGLE = 'input[data-global-category="gift_received"]'
SAVE_BTN = '#birthdate-form button[type="submit"]'
CLEAR_BTN = "#birthdate-clear-btn"
START_BTN = "#delete-account-start-btn"
CONFIRM_BTN = "#delete-account-confirm-btn"
CANCEL_BTN = "#delete-account-cancel-btn"
PANEL = "#delete-account-confirm-panel"

REJECTIONS = [401, 403, 404, 422]
SECTIONS = ["global", "wishlist", "birthdate", "locale"]

_FAKE_FETCH = """(() => {
  const real = window.fetch.bind(window);
  sessionStorage.setItem('__journal', '[]');
  window.__marker = true;
  window.__rules = {};
  window.__waiting = {};
  window.__release = {};
  const gate = (name) => new Promise((resolve) => {
    window.__waiting[name] = true;
    window.__release[name] = resolve;
  });
  window.fetch = async (input, options = {}) => {
    const path = new URL(input, location.href).pathname;
    const method = (options.method || 'GET').toUpperCase();
    if (!path.startsWith('/api/profile/')) return real(input, options);
    const journal = JSON.parse(sessionStorage.getItem('__journal'));
    journal.push([method, path, options.body ? JSON.parse(options.body) : null]);
    sessionStorage.setItem('__journal', JSON.stringify(journal));
    const rule = (window.__rules[`${method} ${path}`] || []).shift() || {kind: 'real'};
    if (rule.hold) await gate(rule.hold);
    if (rule.kind === 'real') return real(input, options);
    if (rule.kind === 'network') throw new TypeError('simulated network loss');
    if (rule.kind === 'commit') await real(input, options);
    const response = new Response(rule.body, {status: rule.status});
    if (rule.holdBody) {
      const readBody = response.json.bind(response);
      response.json = async () => { await gate(rule.holdBody); return readBody(); };
    }
    return response;
  };
})()"""


def _rule(
    kind: str = "status",
    status: int = 500,
    body: Any = None,
    *,
    hold: str | None = None,
    hold_body: str | None = None,
) -> dict[str, Any]:
    text = body if isinstance(body, str) else json.dumps({} if body is None else body)
    return {
        "kind": kind,
        "status": status,
        "body": text,
        "hold": hold,
        "holdBody": hold_body,
    }


LOST = _rule()  # 500 without a write: ambiguous, the value is not saved
UNREADABLE = _rule(status=503)


def _commit() -> dict[str, Any]:
    return _rule("commit")


def _real(hold: str | None = None) -> dict[str, Any]:
    return _rule("real", hold=hold)


def _script(page: CdpPage, method: str, path: str, *rules: dict[str, Any]) -> None:
    key = json.dumps(f"{method} {path}")
    page.evaluate(f"(window.__rules[{key}] ||= []).push(...{json.dumps(rules)})")


def _journal(page: CdpPage) -> list[list[Any]]:
    result: list[list[Any]] = json.loads(page.evaluate("sessionStorage.getItem('__journal')"))
    return result


def _wait_journal(page: CdpPage, length: int) -> None:
    page.wait_for(
        f"{length} requests",
        f"JSON.parse(sessionStorage.getItem('__journal')).length >= {length}",
    )


def _wait_held(page: CdpPage, name: str) -> None:
    page.wait_for(f"held {name}", f"!!window.__waiting[{json.dumps(name)}]")


def _release(page: CdpPage, name: str) -> None:
    page.evaluate(f"window.__release[{json.dumps(name)}]()")


def _wait_reload(page: CdpPage) -> None:
    """Wait (bounded) for a new document; evaluation may fail while navigating."""
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        try:
            if page.evaluate(
                "!window.__marker && document.readyState === 'complete' && "
                "!!document.querySelector('#birthdate-form')"
            ):
                return
        except AssertionError:
            continue
    raise AssertionError("the page did not reload")


def _feedback(page: CdpPage, feedback_id: str) -> dict[str, Any]:
    result: dict[str, Any] = page.evaluate(f"""(() => {{
      const id = {json.dumps(feedback_id)};
      const el = document.getElementById(id);
      const note = document.getElementById(id + '-pending');
      const retry = document.querySelector(`[data-retry-for="${{id}}"]`);
      return {{text: el.textContent,
        kind: el.classList.contains('is-error') ? 'error'
          : el.classList.contains('is-success') ? 'success' : '',
        action: retry ? retry.textContent : null,
        note: note && !note.hidden ? note.textContent : null,
        busy: el.closest('section').getAttribute('aria-busy')}};
    }})()""")
    return result


def _done(page: CdpPage, feedback_id: str, key: str | None = None) -> dict[str, Any]:
    """Wait for a result with no pending work; ``key`` selects the expected message."""
    want = "!!el.textContent" if key is None else f"el.textContent === {json.dumps(t(key, 'en'))}"
    page.wait_for(
        f"result in {feedback_id}: {key}",
        f"(() => {{ const el = document.getElementById({json.dumps(feedback_id)});"
        f" const note = document.getElementById({json.dumps(feedback_id + '-pending')});"
        f" return {want} && !!note && note.hidden; }})()",
    )
    return _feedback(page, feedback_id)


def _expect(
    state: dict[str, Any], key: str, kind: str, action: str | None = None, *, text: str = ""
) -> None:
    assert state["text"] == (text or t(key, "en")), state
    assert state["kind"] == kind, state
    assert state["action"] == (t(action, "en") if action else None), state


def _unknown(page: CdpPage, feedback_id: str) -> dict[str, Any]:
    state = _done(page, feedback_id, "settings.unknown_state")
    _expect(state, "settings.unknown_state", "error", "settings.retry")
    return state


def _js(page: CdpPage, selector: str, expression: str) -> Any:
    return page.evaluate(f"(e => {expression})(document.querySelector({json.dumps(selector)}))")


def _disabled(page: CdpPage, selector: str) -> list[bool]:
    result: list[bool] = page.evaluate(
        f"Array.from(document.querySelectorAll({json.dumps(selector)}), e => e.disabled)"
    )
    return result


def _select(seeded_id: int, category: str = "reminders") -> str:
    return f'select[data-wishlist-id="{seeded_id}"][data-category="{category}"]'


def _locale_btn(code: str) -> str:
    return f'.locale-option[data-locale="{code}"]'


def _badge(page: CdpPage, wishlist_id: int, category: str = "reminders") -> str:
    selector = f'[data-effective-for="{wishlist_id}-{category}"] strong'
    return str(_js(page, selector, "e.textContent.trim()"))


def _tap(page: CdpPage, selector: str) -> None:
    _js(page, selector, "e.click()")


def _choose(page: CdpPage, selector: str, value: str) -> None:
    """Set a select value and emit ``change`` (works on a disabled control too)."""
    _js(
        page,
        selector,
        f"{{ e.value = {json.dumps(value)};"
        " e.dispatchEvent(new Event('change', {bubbles: true})); }",
    )


def _fill_date(page: CdpPage, day: str = "15", month: str = "8", year: str = "") -> None:
    page.evaluate(
        f"document.querySelector('#birth-day').value = {json.dumps(day)};"
        f"document.querySelector('#birth-month').value = {json.dumps(month)};"
        f"document.querySelector('#birth-year').value = {json.dumps(year)}"
    )


def _date_fields(page: CdpPage) -> list[str]:
    result: list[str] = page.evaluate(
        "['day', 'month', 'year'].map(k => document.querySelector('#birth-' + k).value)"
    )
    return result


def _pressed(page: CdpPage) -> dict[str, str]:
    result: dict[str, str] = page.evaluate(
        "Object.fromEntries(Array.from(document.querySelectorAll('.locale-option'),"
        " b => [b.dataset.locale, b.getAttribute('aria-pressed')]))"
    )
    return result


@dataclass(frozen=True)
class Ctx:
    page: CdpPage
    server: BrowserServer
    seeded: Seeded

    @property
    def override_path(self) -> str:
        return f"/api/profile/notifications/wishlists/{self.seeded.wishlist_id}"

    @property
    def select(self) -> str:
        return _select(self.seeded.wishlist_id)

    def api(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        return _api(self.server, self.seeded, method, path, **kwargs)


@dataclass(frozen=True)
class Section:
    """One setting with an ambiguous-outcome flow, driven by its default change."""

    feedback: str
    method: str
    path: str
    read: str
    body: dict[str, Any]
    fallback: str
    act: Callable[[], None]


def _section(ctx: Ctx, name: str) -> Section:
    page = ctx.page
    if name == "global":
        checked = bool(_js(page, TOGGLE, "e.checked"))
        return Section(
            G_FB,
            "PUT",
            GLOBAL,
            PREFS,
            {"settings": {"reminders": not checked}},
            "settings.rejected",
            lambda: _tap(page, TOGGLE),
        )
    if name == "wishlist":
        return Section(
            W_FB,
            "PUT",
            ctx.override_path,
            ctx.override_path,
            {"overrides": {"reminders": False}},
            "settings.rejected",
            lambda: _choose(page, ctx.select, "false"),
        )
    if name == "birthdate":

        def submit() -> None:
            _fill_date(page)
            _tap(page, SAVE_BTN)

        return Section(
            B_FB,
            "PATCH",
            BIRTHDATE,
            PREFS,
            {"day": 15, "month": 8, "year": None},
            "settings.invalid_birthdate",
            submit,
        )
    return Section(
        L_FB,
        "PATCH",
        LOCALE,
        PREFS,
        {"locale": "ru"},
        "settings.save_error",
        lambda: _tap(page, _locale_btn("ru")),
    )


def _mutation(section: Section) -> list[Any]:
    return [section.method, section.path, section.body]


def _read(path: str) -> list[Any]:
    return ["GET", path, None]


@pytest.fixture
def make_ctx(
    seed_wishlist: Callable[..., Seeded],
    wishlist_server: BrowserServer,
    chromium_browser: CdpBrowser,
    _browser_pages: list[CdpPage],
) -> Callable[..., Ctx]:
    """Factory: seed an English user, run ``setup`` over the API, open settings, fake fetch."""

    def factory(setup: Callable[[BrowserServer, Seeded], None] | None = None) -> Ctx:
        seeded = seed_wishlist(["Camera"])
        _set_user_locale(wishlist_server, seeded.owner_token, OWNER_TELEGRAM_ID, "Owner", "en")
        if setup:
            setup(wishlist_server, seeded)
        page = _open(chromium_browser, _browser_pages, wishlist_server, seeded)
        page.evaluate(_FAKE_FETCH)
        return Ctx(page, wishlist_server, seeded)

    return factory


def _second_list(server: BrowserServer, seeded: Seeded) -> None:
    _api(server, seeded, "POST", "/api/wishlists", json={"name": "Second"})


def _category_selects(category: str = "reminders") -> str:
    return f'select[data-wishlist-override][data-category="{category}"]'


# --- 1. success without the expected data -----------------------------------------------------


@pytest.mark.parametrize("name", ["global", "wishlist", "birthdate"])
def test_success_without_data_is_rechecked(name: str, make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    section = _section(ctx, name)
    _script(ctx.page, section.method, section.path, _rule(status=200))
    section.act()
    state = _done(ctx.page, section.feedback)
    _expect(state, "settings.not_saved_after_error", "error")
    assert _journal(ctx.page) == [_mutation(section), _read(section.read)]


def test_locale_success_without_data_reloads_without_read(
    make_ctx: Callable[..., Ctx],
) -> None:
    ctx = make_ctx()
    section = _section(ctx, "locale")
    _script(ctx.page, "PATCH", LOCALE, _rule(status=200))
    section.act()
    _wait_reload(ctx.page)
    assert _journal(ctx.page) == [_mutation(section)]


# --- 2. definite rejections --------------------------------------------------------------------


@pytest.mark.parametrize("status", REJECTIONS)
@pytest.mark.parametrize("name", SECTIONS)
def test_definite_rejection_keeps_state_and_never_reads(
    name: str, status: int, make_ctx: Callable[..., Ctx]
) -> None:
    ctx = make_ctx()
    page = ctx.page
    section = _section(ctx, name)
    toggle, override = _js(page, TOGGLE, "e.checked"), _js(page, ctx.select, "e.value")
    _script(page, section.method, section.path, _rule(status=status))
    section.act()
    _expect(_done(page, section.feedback), section.fallback, "error")
    assert _journal(page) == [_mutation(section)]
    if name == "global":
        assert _js(page, TOGGLE, "[e.checked, e.disabled]") == [toggle, False]
    elif name == "wishlist":
        assert _js(page, ctx.select, "[e.value, e.disabled]") == [override, False]
    elif name == "birthdate":
        assert _date_fields(page) == ["15", "8", ""]
        assert _disabled(page, f"{SAVE_BTN}, {CLEAR_BTN}") == [False, False]
    else:
        assert _pressed(page) == {"en": "true", "ru": "false"}
        assert not any(_disabled(page, ".locale-option"))


def _open_panel(page: CdpPage) -> None:
    _click(page, START_BTN)
    page.wait_for("preview", f"!document.querySelector('{PANEL}').hidden")


@pytest.mark.parametrize("status", REJECTIONS)
def test_deletion_rejection_reenables_buttons(status: int, make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _open_panel(page)
    _script(page, "POST", DELETE, _rule(status=status))
    _tap(page, CONFIRM_BTN)
    _expect(_done(page, D_FB), "settings.delete_failed", "error")
    assert _disabled(page, f"{CONFIRM_BTN}, {CANCEL_BTN}") == [False, False]
    assert not _js(page, PANEL, "e.hidden")
    assert _journal(page) == [_read(PREVIEW), ["POST", DELETE, {"confirm": True}]]


# --- 3 and 4. "in effect" versus "not saved" ---------------------------------------------------


@pytest.mark.parametrize("committed", [True, False])
@pytest.mark.parametrize("name", ["global", "wishlist", "birthdate"])
def test_recheck_reports_whether_value_is_in_effect(
    name: str, committed: bool, make_ctx: Callable[..., Ctx]
) -> None:
    ctx = make_ctx()
    section = _section(ctx, name)
    _script(ctx.page, section.method, section.path, _commit() if committed else LOST)
    section.act()
    state = _done(ctx.page, section.feedback)
    if committed:
        _expect(state, "settings.confirmed_after_error", "success")
    else:
        _expect(state, "settings.not_saved_after_error", "error")


def _stored_birthdate(server: BrowserServer, seeded: Seeded) -> None:
    _api(server, seeded, "PATCH", BIRTHDATE, json={"day": 3, "month": 4, "year": 1990})


def test_birthdate_not_saved_keeps_draft_and_shows_stored(
    make_ctx: Callable[..., Ctx],
) -> None:
    ctx = make_ctx(_stored_birthdate)
    page = ctx.page
    page.evaluate(
        "document.querySelector('#birthdate-current').textContent = 'stale';"
        "document.querySelector('#birthdate-source-label').textContent = 'stale'"
    )
    _script(page, "PATCH", BIRTHDATE, LOST)
    _fill_date(page)
    _tap(page, SAVE_BTN)
    _expect(_done(page, B_FB), "settings.not_saved_after_error", "error")
    assert _date_fields(page) == ["15", "8", ""]
    assert _js(page, "#birthdate-current", "e.textContent") == "03.04.1990"
    assert _js(page, "#birthdate-source-label", "e.textContent.trim()") == t(
        "settings.birthdate_source_explicit", "en"
    )
    assert _disabled(page, f"{SAVE_BTN}, {CLEAR_BTN}") == [False, False]


# --- 5. a global re-check clears the unknown flag of lists -------------------------------------


def test_global_recheck_clears_unknown_wishlist_flag(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _script(page, "PUT", ctx.override_path, LOST)
    _script(page, "GET", ctx.override_path, UNREADABLE)
    _choose(page, ctx.select, "false")
    _unknown(page, W_FB)
    assert _js(page, ctx.select, "[e.disabled, e.dataset.unknown]") == [True, "1"]
    ctx.api("PUT", ctx.override_path, json={"overrides": {"reminders": True}})
    page.evaluate(
        f'document.querySelector(\'[data-effective-for="{ctx.seeded.wishlist_id}-reminders"]'
        " strong').textContent = 'stale'"
    )
    _script(page, "PUT", GLOBAL, _commit())
    _tap(page, TOGGLE)
    _expect(_done(page, G_FB), "settings.confirmed_after_error", "success")
    assert _js(page, ctx.select, "[e.disabled, e.value, e.dataset.unknown || null]") == [
        False,
        "true",
        None,
    ]
    assert _badge(page, ctx.seeded.wishlist_id) == t("settings.state.enabled", "en")


# --- 6. locale message selection after a re-check ----------------------------------------------


@pytest.mark.parametrize(
    ("target", "stored", "key", "kind"),
    [
        ("en", "en", "settings.refreshed", "success"),
        ("ru", "en", "settings.not_saved_after_error", "error"),
        ("ru", "ru", "settings.locale_reload_needed", "success"),
        ("en", "ru", "settings.locale_reload_needed", "success"),
    ],
)
def test_locale_recheck_message(
    target: str, stored: str, key: str, kind: str, make_ctx: Callable[..., Ctx]
) -> None:
    ctx = make_ctx()
    page = ctx.page
    _script(page, "PATCH", LOCALE, LOST)
    _script(page, "GET", PREFS, _rule(status=200, body={"locale": stored}))
    _tap(page, _locale_btn(target))
    reload = "settings.reload" if stored != "en" else None
    _expect(_done(page, L_FB), key, kind, reload)
    assert page.evaluate("window.__marker") is True
    assert not any(_disabled(page, ".locale-option"))
    assert _pressed(page)[stored] == "true"
    journal = [["PATCH", LOCALE, {"locale": target}], _read(PREFS)]
    assert _journal(page) == journal
    if reload:
        _tap(page, f'[data-retry-for="{L_FB}"]')
        _wait_reload(page)
        assert _journal(page) == journal


def test_locale_retry_with_other_locale_reloads(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _script(page, "PATCH", LOCALE, _commit())
    _script(page, "GET", PREFS, UNREADABLE)
    _tap(page, _locale_btn("ru"))
    _unknown(page, L_FB)
    _tap(page, f'[data-retry-for="{L_FB}"]')
    _wait_reload(page)
    assert page.evaluate("document.documentElement.lang") == "ru"
    assert _journal(page) == [["PATCH", LOCALE, {"locale": "ru"}], _read(PREFS), _read(PREFS)]


# --- 7. retry only reads -----------------------------------------------------------------------


@pytest.mark.parametrize("name", SECTIONS)
def test_retry_only_reads_and_keeps_message_until_result(
    name: str, make_ctx: Callable[..., Ctx]
) -> None:
    ctx = make_ctx()
    page = ctx.page
    section = _section(ctx, name)
    _script(page, section.method, section.path, LOST)
    _script(
        page,
        "GET",
        section.read,
        UNREADABLE,
        _rule(status=503, hold="again"),
        _real(hold="good"),
    )
    section.act()
    _unknown(page, section.feedback)
    for count, name_of_gate in ((3, "again"), (4, "good")):
        _retry(page, section.feedback)
        _wait_held(page, name_of_gate)
        state = _feedback(page, section.feedback)
        _expect(state, "settings.unknown_state", "error", "settings.retry")
        _release(page, name_of_gate)
        _wait_journal(page, count)
        if name_of_gate == "again":
            _unknown(page, section.feedback)
    _expect(
        _done(page, section.feedback, "settings.not_saved_after_error"),
        "settings.not_saved_after_error",
        "error",
    )
    read = _read(section.read)
    assert _journal(page) == [_mutation(section), read, read, read]


# --- 8. exact request order and count ----------------------------------------------------------


@pytest.mark.parametrize("outcome", ["success", "reject", "ambiguous", "retry"])
@pytest.mark.parametrize("name", SECTIONS)
def test_request_journal(name: str, outcome: str, make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    section = _section(ctx, name)
    expected = [_mutation(section)]
    if outcome == "reject":
        _script(page, section.method, section.path, _rule(status=422))
    elif outcome != "success":
        _script(page, section.method, section.path, LOST)
        expected.append(_read(section.read))
        if outcome == "retry":
            _script(page, "GET", section.read, UNREADABLE)
            expected.append(_read(section.read))
    section.act()
    if outcome == "success" and name == "locale":
        _wait_reload(page)
    elif outcome == "retry":
        _unknown(page, section.feedback)
        _retry(page, section.feedback)
        _done(page, section.feedback, "settings.not_saved_after_error")
    else:
        key = {
            "success": "settings.saved",
            "reject": section.fallback,
            "ambiguous": "settings.not_saved_after_error",
        }[outcome]
        _done(page, section.feedback, key)
    assert _journal(page) == expected


def test_birthdate_clear_journal(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx(_stored_birthdate)
    _tap(ctx.page, CLEAR_BTN)
    _done(ctx.page, B_FB, "settings.saved")
    assert _journal(ctx.page) == [["PATCH", BIRTHDATE, {"clear": True}]]


def test_deletion_journal(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _open_panel(page)
    _script(page, "POST", DELETE, _rule(status=200))
    _tap(page, CONFIRM_BTN)
    _done(page, D_FB, "settings.delete_completed")
    assert _journal(page) == [_read(PREVIEW), ["POST", DELETE, {"confirm": True}]]


# --- 9. queue inside a category ----------------------------------------------------------------


@pytest.mark.parametrize("first", ["saved", "rejected"])
def test_category_queue_between_toggle_and_override(
    first: str, make_ctx: Callable[..., Ctx]
) -> None:
    ctx = make_ctx()
    page = ctx.page
    toggle = _section(ctx, "global")
    override = _section(ctx, "wishlist")
    initial = _js(page, TOGGLE, "e.checked")
    rule = _real(hold="first") if first == "saved" else _rule(status=422, hold="first")
    _script(page, "PUT", GLOBAL, rule)
    toggle.act()
    _wait_held(page, "first")
    override.act()
    assert _journal(page) == [_mutation(toggle)]
    _release(page, "first")
    _done(page, W_FB, "settings.saved")
    assert _journal(page) == [_mutation(toggle), _mutation(override)]
    assert _js(page, TOGGLE, "e.checked") is (not initial if first == "saved" else initial)
    assert _js(page, ctx.select, "[e.value, e.disabled]") == ["false", False]
    assert ctx.api("GET", ctx.override_path)["overrides"]["reminders"] is False


@pytest.mark.parametrize("first", ["saved", "rejected"])
@pytest.mark.parametrize("name", ["global", "wishlist"])
def test_queued_change_sends_value_chosen_at_event_time(
    name: str, first: str, make_ctx: Callable[..., Ctx]
) -> None:
    ctx = make_ctx()
    page = ctx.page
    section = _section(ctx, name)
    initial = _js(page, TOGGLE, "e.checked")
    rule = _real(hold="first") if first == "saved" else _rule(status=422, hold="first")
    _script(page, "PUT", section.path, rule)
    _script(page, "PUT", section.path, _real(hold="second"))
    section.act()
    _wait_held(page, "first")
    if name == "global":
        _js(
            page,
            TOGGLE,
            f"{{ e.checked = {json.dumps(initial)};"
            " e.dispatchEvent(new Event('change', {bubbles: true})); }",
        )
        second = {"settings": {"reminders": initial}}
        label = t("settings.state.enabled" if initial else "settings.state.disabled", "en")
        assert _js(page, "#state-reminders", "e.textContent") == label
    else:
        _choose(page, ctx.select, "true")
        second = {"overrides": {"reminders": True}}
    assert _journal(page) == [_mutation(section)]
    _release(page, "first")
    _wait_held(page, "second")
    assert _journal(page) == [_mutation(section), ["PUT", section.path, second]]
    _release(page, "second")
    _done(page, section.feedback, "settings.saved")
    if name == "global":
        assert _js(page, TOGGLE, "e.checked") is initial
    else:
        assert _js(page, ctx.select, "e.value") == "true"


# --- 10. a second action is ignored ------------------------------------------------------------


def test_birthdate_second_action_is_ignored(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    section = _section(ctx, "birthdate")
    _script(page, "PATCH", BIRTHDATE, _real(hold="save"))
    section.act()
    _wait_held(page, "save")
    page.evaluate(
        f"""(() => {{
          window.__reached = 0;
          const form = document.querySelector('#birthdate-form');
          const clear = document.querySelector('{CLEAR_BTN}');
          form.addEventListener('submit', () => window.__reached++);
          clear.addEventListener('click', () => window.__reached++);
          form.dispatchEvent(new Event('submit', {{bubbles: true, cancelable: true}}));
          clear.dispatchEvent(new MouseEvent('click'));
        }})()"""
    )
    assert page.evaluate("window.__reached") == 2
    assert _journal(page) == [_mutation(section)]
    _release(page, "save")
    _done(page, B_FB, "settings.saved")
    assert _journal(page) == [_mutation(section)]


def test_locale_second_action_is_ignored(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    section = _section(ctx, "locale")
    _script(page, "PATCH", LOCALE, _rule(status=422, hold="save"))
    section.act()
    _wait_held(page, "save")
    _js(page, _locale_btn("en"), "{ e.disabled = false; e.click(); }")
    assert _journal(page) == [_mutation(section)]
    _release(page, "save")
    _done(page, L_FB, "settings.save_error")
    assert _journal(page) == [_mutation(section)]


# --- 11. server detail versus page text --------------------------------------------------------

DETAIL_CASES = [
    (422, {"detail": "Server detail"}, True),
    (422, {"detail": "   "}, False),
    (422, {"detail": [{"msg": "x"}]}, False),
    (403, {"detail": "Server detail"}, False),
]


@pytest.mark.parametrize(("status", "body", "shown"), DETAIL_CASES)
@pytest.mark.parametrize("name", [*SECTIONS, "deletion"])
def test_server_detail_only_for_422_text(
    name: str,
    status: int,
    body: dict[str, Any],
    shown: bool,
    make_ctx: Callable[..., Ctx],
) -> None:
    ctx = make_ctx()
    page = ctx.page
    rule = _rule(status=status, body=body)
    if name == "deletion":
        _open_panel(page)
        _script(page, "POST", DELETE, rule)
        _tap(page, CONFIRM_BTN)
        feedback, fallback = D_FB, "settings.delete_failed"
    else:
        section = _section(ctx, name)
        _script(page, section.method, section.path, rule)
        section.act()
        feedback, fallback = section.feedback, section.fallback
    _expect(_done(page, feedback), fallback, "error", text="Server detail" if shown else "")


def test_birthdate_rejection_shows_page_text_before_detail(
    make_ctx: Callable[..., Ctx],
) -> None:
    ctx = make_ctx()
    page = ctx.page
    _script(
        page,
        "PATCH",
        BIRTHDATE,
        _rule(status=422, body={"detail": "Server detail"}, hold_body="body"),
    )
    _section(ctx, "birthdate").act()
    _wait_held(page, "body")
    state = _feedback(page, B_FB)
    _expect(state, "settings.invalid_birthdate", "error")
    assert state["note"] == t("settings.saving", "en")
    assert _disabled(page, f"{SAVE_BTN}, {CLEAR_BTN}") == [False, False]
    _release(page, "body")
    _expect(_done(page, B_FB), "", "error", text="Server detail")


# --- 12. account deletion ----------------------------------------------------------------------


def test_deletion_focus_and_cancel(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _open_panel(page)
    assert page.evaluate("document.activeElement.id") == CANCEL_BTN[1:]
    assert _js(page, START_BTN, "e.disabled")
    page.evaluate(f"document.getElementById('{D_FB}').textContent = 'old'")
    _tap(page, CANCEL_BTN)
    assert _js(page, PANEL, "e.hidden")
    assert page.evaluate("document.activeElement.id") == START_BTN[1:]
    assert not _js(page, START_BTN, "e.disabled")
    assert _feedback(page, D_FB)["text"] == ""
    assert _journal(page) == [_read(PREVIEW)]


@pytest.mark.parametrize(
    "rule",
    [_rule("network"), _rule(status=500), _rule(status=200, body="not json")],
    ids=["network", "server", "unreadable"],
)
def test_deletion_preview_failure(rule: dict[str, Any], make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _script(page, "GET", PREVIEW, rule)
    _tap(page, START_BTN)
    _expect(_done(page, D_FB), "settings.delete_preview_failed", "error")
    assert not _js(page, START_BTN, "e.disabled")
    assert _js(page, PANEL, "e.hidden")


@pytest.mark.parametrize("rule", [_rule("network"), _rule(status=500)], ids=["network", "server"])
def test_deletion_unknown_offers_reload(rule: dict[str, Any], make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _open_panel(page)
    _script(page, "POST", DELETE, rule)
    _tap(page, CONFIRM_BTN)
    _expect(_done(page, D_FB), "settings.delete_unknown", "error", "settings.reload")
    assert _disabled(page, f"{CONFIRM_BTN}, {CANCEL_BTN}") == [True, True]
    _tap(page, f'[data-retry-for="{D_FB}"]')
    _wait_reload(page)
    assert _journal(page) == [_read(PREVIEW), ["POST", DELETE, {"confirm": True}]]


def test_deletion_completed_ignores_cancel_while_pending(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _open_panel(page)
    _script(page, "POST", DELETE, _rule(status=200, hold="delete"))
    _tap(page, CONFIRM_BTN)
    _wait_held(page, "delete")
    assert _disabled(page, f"{CONFIRM_BTN}, {CANCEL_BTN}") == [True, True]
    _js(page, CANCEL_BTN, "e.dispatchEvent(new MouseEvent('click'))")
    assert not _js(page, PANEL, "e.hidden")
    assert _js(page, START_BTN, "e.disabled")
    _release(page, "delete")
    _expect(_done(page, D_FB), "settings.delete_completed", "success")
    assert _js(page, PANEL, "e.hidden")
    assert _js(page, "#delete-account-entry", "e.hidden")


# --- 13. pending note and aria-busy ------------------------------------------------------------


def _assert_pending(page: CdpPage, feedback_id: str, key: str = "settings.saving") -> None:
    state = _feedback(page, feedback_id)
    assert (state["note"], state["busy"]) == (t(key, "en"), "true"), state


def _assert_idle(page: CdpPage, feedback_id: str) -> None:
    state = _feedback(page, feedback_id)
    assert (state["note"], state["busy"]) == (None, "false"), state


@pytest.mark.parametrize("name", SECTIONS)
def test_pending_note_and_busy(name: str, make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    section = _section(ctx, name)
    _script(page, section.method, section.path, _rule(status=422, hold="send"))
    section.act()
    _wait_held(page, "send")
    _assert_pending(page, section.feedback)
    _release(page, "send")
    _done(page, section.feedback)
    _assert_idle(page, section.feedback)


def test_deletion_pending_notes(make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx()
    page = ctx.page
    _script(page, "GET", PREVIEW, _real(hold="preview"))
    _tap(page, START_BTN)
    _wait_held(page, "preview")
    _assert_pending(page, D_FB)
    assert _js(page, START_BTN, "e.disabled")
    _release(page, "preview")
    page.wait_for("preview", f"!document.querySelector('{PANEL}').hidden")
    _assert_idle(page, D_FB)
    _script(page, "POST", DELETE, _rule(status=422, hold="delete"))
    _tap(page, CONFIRM_BTN)
    _wait_held(page, "delete")
    _assert_pending(page, D_FB, "settings.deleting")
    _release(page, "delete")
    _done(page, D_FB)
    _assert_idle(page, D_FB)


# --- 14. what an unconfirmed value locks -------------------------------------------------------


@pytest.mark.parametrize("name", ["global", "wishlist", "locale"])
def test_unknown_value_lock_scope(name: str, make_ctx: Callable[..., Ctx]) -> None:
    ctx = make_ctx(_second_list)
    page = ctx.page
    section = _section(ctx, name)
    _script(page, section.method, section.path, LOST)
    _script(page, "GET", section.read, UNREADABLE)
    section.act()
    _unknown(page, section.feedback)
    selects = _disabled(page, _category_selects())
    assert len(selects) == 2
    assert not any(_disabled(page, _category_selects("gift_received")))
    assert not any(_disabled(page, OTHER_TOGGLE))
    if name == "global":
        assert _disabled(page, TOGGLE) == [True] and selects == [True, True]
    elif name == "wishlist":
        assert _disabled(page, TOGGLE) == [False]
        assert _disabled(page, ctx.select) == [True] and sum(selects) == 1
    else:
        assert _disabled(page, ".locale-option") == [True, True]
        assert _disabled(page, TOGGLE) == [False] and not any(selects)


# --- 15. birthdate form and labels -------------------------------------------------------------


def test_birthdate_success_keeps_form_and_updates_labels(
    make_ctx: Callable[..., Ctx],
) -> None:
    ctx = make_ctx()
    page = ctx.page
    page.evaluate("document.querySelector('#birthdate-source-label').textContent = 'stale'")
    _fill_date(page, "05", "8")
    _tap(page, SAVE_BTN)
    _done(page, B_FB, "settings.saved")
    explicit = t("settings.birthdate_source_explicit", "en")
    assert _date_fields(page) == ["05", "8", ""]
    assert _js(page, "#birthdate-current", "e.textContent") == "05.08"
    assert _js(page, "#birthdate-source-label", "e.textContent") == explicit
    assert _disabled(page, f"{SAVE_BTN}, {CLEAR_BTN}") == [False, False]
    page.evaluate(f"document.getElementById('{B_FB}').textContent = ''")
    _tap(page, CLEAR_BTN)
    _done(page, B_FB, "settings.saved")
    assert _date_fields(page) == ["", "", ""]
    assert _js(page, "#birthdate-current", "e.textContent") == t("settings.birthdate_empty", "en")


# --- 16. shared feedback areas -----------------------------------------------------------------


def _pair(ctx: Ctx, name: str) -> tuple[str, str, str, Callable[[], None], Callable[[], None]]:
    """Two settings of different categories that share one feedback area.

    Returns:
        Feedback id, first control, first mutation path and the two actions.
    """
    page = ctx.page
    if name == "global":
        return (
            G_FB,
            TOGGLE,
            GLOBAL,
            lambda: _tap(page, TOGGLE),
            lambda: _tap(page, OTHER_TOGGLE),
        )
    other = _select(ctx.seeded.wishlist_id, "gift_received")
    return (
        W_FB,
        ctx.select,
        ctx.override_path,
        lambda: _choose(page, ctx.select, "false"),
        lambda: _choose(page, other, "false"),
    )


@pytest.mark.parametrize("name", ["global", "wishlist"])
def test_shared_area_new_result_removes_other_retry(
    name: str, make_ctx: Callable[..., Ctx]
) -> None:
    ctx = make_ctx()
    page = ctx.page
    feedback, control, path, first, second = _pair(ctx, name)
    _script(page, "PUT", path, LOST)
    _script(page, "GET", PREFS if name == "global" else path, UNREADABLE)
    first()
    _unknown(page, feedback)
    second()
    _expect(_done(page, feedback, "settings.saved"), "settings.saved", "success")
    assert _js(page, control, "[e.disabled, e.dataset.unknown]") == [True, "1"]


@pytest.mark.parametrize("name", ["global", "wishlist"])
def test_shared_area_one_finish_clears_common_pending(
    name: str, make_ctx: Callable[..., Ctx]
) -> None:
    ctx = make_ctx()
    page = ctx.page
    feedback, control, path, first, second = _pair(ctx, name)
    _script(page, "PUT", path, _real(hold="first"))
    first()
    _wait_held(page, "first")
    second()
    _done(page, feedback, "settings.saved")
    _assert_idle(page, feedback)
    assert _js(page, control, "e.disabled")
    _release(page, "first")
    page.wait_for("first done", f"!document.querySelector({json.dumps(control)}).disabled")


# --- 17-20. second press of retry --------------------------------------------------------------


@pytest.mark.parametrize("name", SECTIONS)
def test_second_retry_press(name: str, make_ctx: Callable[..., Ctx]) -> None:
    queued = name in ("global", "wishlist")
    ctx = make_ctx(_second_list)
    page = ctx.page
    section = _section(ctx, name)
    feedback = section.feedback
    _script(page, section.method, section.path, LOST)
    _script(page, "GET", section.read, UNREADABLE, _real(hold="one"), _real(hold="two"))
    section.act()
    _unknown(page, feedback)
    retry = f'[data-retry-for="{feedback}"]'

    def assert_locked() -> None:
        _assert_pending(page, feedback)
        if queued:
            assert _disabled(page, TOGGLE) == [True]
            assert _disabled(page, _category_selects()) == [True, True]
            assert _js(page, TOGGLE, "e.getAttribute('aria-busy')") == "true"
        elif name == "birthdate":
            assert _disabled(page, f"{SAVE_BTN}, {CLEAR_BTN}") == [True, True]
        else:
            assert _disabled(page, ".locale-option") == [True, True]

    _tap(page, retry)
    _wait_held(page, "one")
    _tap(page, retry)
    assert _js(page, retry, "[e.disabled, e.getClientRects().length > 0]") == [False, True]
    _expect(_feedback(page, feedback), "settings.unknown_state", "error", "settings.retry")
    read = _read(section.read)
    assert _journal(page) == [_mutation(section), read, read]
    assert_locked()
    _release(page, "one")
    if queued:
        _wait_held(page, "two")
        _expect(_feedback(page, feedback), "settings.not_saved_after_error", "error")
        assert_locked()
        _release(page, "two")
    _done(page, feedback, "settings.not_saved_after_error")
    _assert_idle(page, feedback)
    assert _journal(page) == [_mutation(section), read, read, *([read] if queued else [])]
    if queued:
        assert not any(_disabled(page, f"{TOGGLE}, {_category_selects()}"))
        assert _js(page, TOGGLE, "e.getAttribute('aria-busy')") is None
    elif name == "birthdate":
        assert _disabled(page, f"{SAVE_BTN}, {CLEAR_BTN}") == [False, False]
    else:
        assert _disabled(page, ".locale-option") == [False, False]
