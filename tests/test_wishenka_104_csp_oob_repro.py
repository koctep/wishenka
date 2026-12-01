"""Red failing repro tests for WISHENKA-104.

Covers:
1. Single source of truth for `#quick-add-input` and OOB reset partials (no hardcoded
   OOB HTML literals in `wishenka/web/routes/items_ui.py`).
2. HTTP contract parity for OOB responses (`quick`, `edit`, `archive`, `restore`)
   with zero inline scripts, `on*` handlers, or `style` attributes.
3. Telegram WebApp `HapticFeedback` and `visualViewport` keyboard-offset wiring in
   `wishenka/web/static/app.js` and `wishenka/web/static/miniapp.css`.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from tests.receipt_support import AppEnv, app_env
from tests.receipt_ui_support import Wish, hx, on_attributes, parse, seed_list

pytestmark = pytest.mark.timeout(30)

REPO_ROOT = Path(__file__).resolve().parent.parent
PARTIALS_DIR = REPO_ROOT / "wishenka" / "web" / "templates" / "partials"
ITEMS_UI_PATH = REPO_ROOT / "wishenka" / "web" / "routes" / "items_ui.py"
APP_JS_PATH = REPO_ROOT / "wishenka" / "web" / "static" / "app.js"
MINIAPP_CSS_PATH = REPO_ROOT / "wishenka" / "web" / "static" / "miniapp.css"


@pytest.fixture
def env(tmp_path: Path) -> Iterator[AppEnv]:
    """Open create_app on an isolated SQLite file with bearer sessions."""
    with app_env(tmp_path) as opened:
        yield opened


def _assert_strict_csp_fragment(soup: BeautifulSoup) -> None:
    inline_scripts = [tag.get_text() for tag in soup.find_all("script") if not tag.get("src")]
    assert inline_scripts == [], f"expected no inline <script> tags, found {len(inline_scripts)}"
    handlers = on_attributes(soup)
    assert handlers == [], f"expected no inline on* attributes, found {handlers}"
    styled = [tag.name for tag in soup.select("[style]")]
    assert styled == [], f"expected no inline style attributes, found {styled}"


def test_quick_add_input_and_oob_resets_partials_exist_and_compose() -> None:
    """Quick-add input and OOB resets live in dedicated Jinja2 partials without duplication."""
    quick_add_input_tpl = PARTIALS_DIR / "item_quick_add_input.html"
    oob_resets_tpl = PARTIALS_DIR / "item_oob_resets.html"
    quick_add_tpl = PARTIALS_DIR / "item_quick_add.html"

    assert quick_add_input_tpl.is_file(), f"missing partial: {quick_add_input_tpl}"
    assert oob_resets_tpl.is_file(), f"missing partial: {oob_resets_tpl}"

    quick_add_src = quick_add_tpl.read_text(encoding="utf-8")
    assert "partials/item_quick_add_input.html" in quick_add_src, (
        "item_quick_add.html must include partials/item_quick_add_input.html"
    )
    assert 'id="quick-add-input"' not in quick_add_src, (
        "item_quick_add.html must not duplicate <input id='quick-add-input'>"
    )

    oob_resets_src = oob_resets_tpl.read_text(encoding="utf-8")
    assert "partials/item_quick_add_input.html" in oob_resets_src, (
        "item_oob_resets.html must include partials/item_quick_add_input.html"
    )


def test_items_ui_has_no_hardcoded_oob_html_literals() -> None:
    """``items_ui.py`` must render OOB resets via template partials, not string literals."""
    source = ITEMS_UI_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(ITEMS_UI_PATH))

    forbidden_markers = (
        'id="quick-add-input"',
        'id="item-modal-container" hx-swap-oob',
        'id="empty-items-placeholder" hx-swap-oob',
        'id="quick-add-preview-target" hx-swap-oob',
        'id="item-card-',
    )
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for marker in forbidden_markers:
                if marker in node.value:
                    found.append((node.lineno, marker))

    assert found == [], f"hardcoded OOB HTML literals found in items_ui.py: {found}"
    assert "partials/item_oob_resets.html" in source, (
        "items_ui.py must render partials/item_oob_resets.html"
    )


def test_oob_responses_match_quick_add_input_contract_and_strict_csp(env: AppEnv) -> None:
    """Quick-add, edit, archive, and restore OOB responses stay consistent and CSP-clean."""
    client, sessions, app = env
    wishlist_id, (item_id, *_rest) = seed_list(app, [Wish("Kettle", 2)])

    page_resp = client.get(f"/web/wishlists/{wishlist_id}", headers=hx(sessions))
    assert page_resp.status_code == 200, page_resp.text
    page_soup = parse(page_resp.text)
    page_input = page_soup.select_one("#quick-add-input")
    assert page_input is not None

    quick_resp = client.post(
        f"/web/wishlists/{wishlist_id}/items/quick",
        data={"raw_input": "Desk Lamp"},
        headers=hx(sessions),
    )
    assert quick_resp.status_code == 201, quick_resp.text
    quick_soup = parse(quick_resp.text)
    _assert_strict_csp_fragment(quick_soup)

    oob_input = quick_soup.select_one('#quick-add-input[hx-swap-oob="true"]')
    assert oob_input is not None
    assert oob_input.get("value", "") == ""
    for attr in (
        "type",
        "name",
        "placeholder",
        "autocomplete",
        "hx-post",
        "hx-trigger",
        "hx-target",
        "hx-swap",
    ):
        assert oob_input.get(attr) == page_input.get(attr), (
            f"OOB #quick-add-input attr {attr!r} mismatch: "
            f"{oob_input.get(attr)!r} != {page_input.get(attr)!r}"
        )

    assert quick_soup.select_one('#quick-add-preview-target[hx-swap-oob="innerHTML"]') is not None
    assert quick_soup.select_one('#empty-items-placeholder[hx-swap-oob="delete"]') is not None
    assert quick_soup.select_one('#item-modal-container[hx-swap-oob="innerHTML"]') is not None

    edit_resp = client.post(
        f"/web/wishlists/{wishlist_id}/items/{item_id}/edit",
        data={"title": "Kettle Pro", "quantity": "2"},
        headers=hx(sessions),
    )
    assert edit_resp.status_code == 200, edit_resp.text
    edit_soup = parse(edit_resp.text)
    _assert_strict_csp_fragment(edit_soup)
    assert edit_soup.select_one('#item-modal-container[hx-swap-oob="innerHTML"]') is not None

    archive_resp = client.post(
        f"/web/wishlists/{wishlist_id}/items/{item_id}/archive",
        headers=hx(sessions),
    )
    assert archive_resp.status_code == 200, archive_resp.text
    archive_soup = parse(archive_resp.text)
    _assert_strict_csp_fragment(archive_soup)
    assert archive_soup.select_one(f'#item-card-{item_id}[hx-swap-oob="delete"]') is not None
    assert archive_soup.select_one('#item-modal-container[hx-swap-oob="innerHTML"]') is not None

    restore_resp = client.post(
        f"/web/wishlists/{wishlist_id}/items/{item_id}/restore",
        headers=hx(sessions),
    )
    assert restore_resp.status_code == 200, restore_resp.text
    restore_soup = parse(restore_resp.text)
    _assert_strict_csp_fragment(restore_soup)
    assert restore_soup.select_one('#empty-items-placeholder[hx-swap-oob="delete"]') is not None


def test_app_js_wires_haptic_feedback_and_visual_viewport_offset() -> None:
    """``app.js`` must wire Telegram HapticFeedback and visualViewport keyboard offset."""
    js_src = APP_JS_PATH.read_text(encoding="utf-8")

    assert "HapticFeedback" in js_src, "app.js must integrate Telegram.WebApp.HapticFeedback"
    assert "isVersionAtLeast('6.1')" in js_src or 'isVersionAtLeast("6.1")' in js_src, (
        "app.js must guard HapticFeedback with isVersionAtLeast('6.1')"
    )
    assert "selectionChanged" in js_src, "app.js must trigger selectionChanged on quantity stepper"
    assert "impactOccurred" in js_src, "app.js must trigger impactOccurred on modal/preview clear"

    assert "visualViewport" in js_src, "app.js must subscribe to window.visualViewport"
    assert "--quick-add-keyboard-offset" in js_src, (
        "app.js must update --quick-add-keyboard-offset CSS custom property"
    )


def test_miniapp_css_uses_quick_add_keyboard_offset() -> None:
    """``miniapp.css`` must position quick-add bar and main padding with keyboard offset."""
    css_src = MINIAPP_CSS_PATH.read_text(encoding="utf-8")
    assert "--quick-add-keyboard-offset" in css_src, (
        "miniapp.css must use var(--quick-add-keyboard-offset, 0px) "
        "for .quick-add-container and main"
    )
