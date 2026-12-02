"""Currency persistence contract for Miravia previews, using local test clients only."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_wish_items_crud_api import auth_header
from wishenka.auth.session import SessionTokenService

pytestmark = pytest.mark.timeout(30)
pytest_plugins = ["tests.test_wish_items_crud_api"]


def test_api_omitted_miravia_currency_is_not_defaulted(
    test_app: tuple[TestClient, SessionTokenService, FastAPI],
) -> None:
    client, sessions, _ = test_app
    headers = auth_header(sessions, 101, "Alice")
    wishlist = client.post("/api/wishlists", json={"name": "Miravia"}, headers=headers)
    items = f"/api/wishlists/{wishlist.json()['id']}/items"
    link = "https://miravia.es/p/x-i123456.html"

    blank = client.post(items, json={"title": "No price", "link": link}, headers=headers)
    assert blank.status_code == 201
    assert blank.json()["price"] is None and blank.json()["currency"] is None
    persisted = client.get(f"{items}/{blank.json()['id']}", headers=headers)
    assert persisted.json()["currency"] is None

    rejected = client.post(
        items, json={"title": "Missing currency", "link": link, "price": 12.34}, headers=headers
    )
    assert rejected.status_code == 422
    assert len(client.get(items, headers=headers).json()) == 1

    for currency in ("EUR", "RUB"):
        explicit = client.post(
            items,
            json={"title": currency, "link": link, "price": 12.34, "currency": currency},
            headers=headers,
        )
        assert explicit.status_code == 201
        assert explicit.json()["currency"] == currency

    legacy = client.post(
        items,
        json={"title": "Other", "link": "https://example.com/item", "price": 12.34},
        headers=headers,
    )
    assert legacy.status_code == 201 and legacy.json()["currency"] == "RUB"


def test_api_preserves_explicit_absent_currency_and_accepts_explicit_eur(
    test_app: tuple[TestClient, SessionTokenService, FastAPI],
) -> None:
    client, sessions, _ = test_app
    headers = auth_header(sessions, 101, "Alice")
    wishlist = client.post("/api/wishlists", json={"name": "Miravia"}, headers=headers)
    assert wishlist.status_code == 201
    items = f"/api/wishlists/{wishlist.json()['id']}/items"
    created = client.post(
        items,
        json={
            "title": "Miravia wish",
            "link": "https://miravia.es/p/x-i123456.html",
            "price": None,
            "currency": None,
        },
        headers=headers,
    )
    assert created.status_code == 201
    item: dict[str, Any] = created.json()
    assert item["price"] is None and item["currency"] is None
    retrieved = client.get(f"{items}/{item['id']}", headers=headers)
    assert retrieved.status_code == 200
    assert retrieved.json()["price"] is None and retrieved.json()["currency"] is None
    renamed = client.patch(f"{items}/{item['id']}", json={"title": "Renamed"}, headers=headers)
    assert renamed.status_code == 200 and renamed.json()["currency"] is None
    missing_currency = client.patch(f"{items}/{item['id']}", json={"price": 12.34}, headers=headers)
    assert missing_currency.status_code in (400, 422)
    changed = client.patch(
        f"{items}/{item['id']}", json={"price": 12.34, "currency": "EUR"}, headers=headers
    )
    assert changed.status_code == 200
    reread = client.get(f"{items}/{item['id']}", headers=headers).json()
    assert reread["price"] == 12.34 and reread["currency"] == "EUR"


def test_miravia_quick_add_keeps_currency_empty(
    test_app: tuple[TestClient, SessionTokenService, FastAPI],
) -> None:
    client, sessions, _ = test_app
    headers = auth_header(sessions, 101, "Alice")
    wishlist = client.post("/api/wishlists", json={"name": "Miravia"}, headers=headers)
    assert wishlist.status_code == 201
    wishlist_id = wishlist.json()["id"]
    response = client.post(
        f"/web/wishlists/{wishlist_id}/items/quick",
        data={
            "raw_input": "https://miravia.es/p/x-i123456.html",
            "title": "Miravia wish",
            "link": "https://miravia.es/p/x-i123456.html",
            "price": "",
            "currency": "",
        },
        headers=headers | {"HX-Request": "true"},
    )
    assert response.status_code in (200, 201)
    items = client.get(f"/api/wishlists/{wishlist_id}/items", headers=headers)
    assert items.status_code == 200
    assert len(items.json()) == 1
    assert items.json()[0]["price"] is None and items.json()[0]["currency"] is None


def test_preview_form_submits_empty_currency(
    test_app: tuple[TestClient, SessionTokenService, FastAPI], monkeypatch: pytest.MonkeyPatch
) -> None:
    from bs4 import BeautifulSoup

    from wishenka.items.schemas import ItemPreviewDTO
    from wishenka.items.service import ItemPreviewService

    client, sessions, _ = test_app
    headers = auth_header(sessions, 101, "Alice")
    wishlist = client.post("/api/wishlists", json={"name": "Miravia"}, headers=headers)
    assert wishlist.status_code == 201
    link = "https://miravia.es/p/x-i123456.html"

    async def preview(*_args: Any, **_kwargs: Any) -> ItemPreviewDTO:
        return ItemPreviewDTO(url=link, title="Wish", store_name="Miravia", currency=None)

    monkeypatch.setattr(ItemPreviewService, "fetch_preview", preview)
    response = client.post(
        f"/web/wishlists/{wishlist.json()['id']}/items/preview",
        data={"raw_input": link},
        headers=headers | {"HX-Request": "true"},
    )
    assert response.status_code == 200
    currency = BeautifulSoup(response.text, "html.parser").find("input", attrs={"name": "currency"})
    assert currency is not None
    assert currency.get("value") == ""


@pytest.mark.asyncio
async def test_bot_preserves_missing_currency_on_save(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_bot_capture_repro import _action, _item, _setup
    from wishenka.items.schemas import ItemPreviewDTO

    harness, store, users, ids, preview = await _setup(tmp_path, monkeypatch)
    link = "https://miravia.es/p/x-i123456.html"
    preview.preview.return_value = ItemPreviewDTO(
        title="Wish", url=link, store_name="Miravia", price=None, currency=None
    )
    try:
        await harness.text(link, forwarded=True)
        await harness.callback(_action(harness.last_message(), ("save", "сохран")))
        item = await _item(store, ids[0])
        assert item.price is None and item.currency is None
    finally:
        await harness.bot.session.close()
        await users.engine.dispose()
        await store.engine.dispose()


def test_manual_price_requires_explicit_currency_for_miravia(
    test_app: tuple[TestClient, SessionTokenService, FastAPI],
) -> None:
    client, sessions, _ = test_app
    headers = auth_header(sessions, 101, "Alice")
    wishlist = client.post("/api/wishlists", json={"name": "Miravia"}, headers=headers)
    assert wishlist.status_code == 201
    items = f"/api/wishlists/{wishlist.json()['id']}/items"
    result = client.post(
        items,
        json={
            "title": "Wish",
            "link": "https://miravia.es/p/x-i123456.html",
            "price": 12.34,
            "currency": None,
        },
        headers=headers,
    )
    assert result.status_code == 422
    assert client.get(items, headers=headers).json() == []


@pytest.mark.parametrize("endpoint", ["quick", "new"])
def test_web_omitted_currency_respects_miravia_and_legacy_defaults(
    test_app: tuple[TestClient, SessionTokenService, FastAPI], endpoint: str
) -> None:
    client, sessions, _ = test_app
    headers = auth_header(sessions, 101, "Alice")
    wishlist = client.post("/api/wishlists", json={"name": "Miravia"}, headers=headers)
    wishlist_id = wishlist.json()["id"]
    url = f"/web/wishlists/{wishlist_id}/items/{endpoint}"
    items_url = f"/api/wishlists/{wishlist_id}/items"
    link = "https://miravia.es/p/x-i123456.html"
    fields = {"title": "Wish", "link": link, "raw_input": link}
    hx_headers = headers | {"HX-Request": "true"}

    saved = client.post(url, data=fields, headers=hx_headers)
    assert saved.status_code in (200, 201)
    items = client.get(items_url, headers=headers).json()
    assert len(items) == 1 and items[0]["currency"] is None and items[0]["price"] is None

    rejected = client.post(url, data=fields | {"price": "12.34"}, headers=hx_headers)
    assert rejected.status_code == 400
    assert len(client.get(items_url, headers=headers).json()) == 1

    accepted = client.post(
        url, data=fields | {"price": "12.34", "currency": "EUR"}, headers=hx_headers
    )
    assert accepted.status_code in (200, 201)
    other = client.post(
        url,
        data={"title": "Other", "link": "https://example.com/item", "price": "12.34"},
        headers=hx_headers,
    )
    assert other.status_code in (200, 201)
    currencies = [item["currency"] for item in client.get(items_url, headers=headers).json()]
    assert sorted(str(value) for value in currencies) == ["EUR", "None", "RUB"]


def test_web_edit_omitted_currency_does_not_invent_miravia_currency(
    test_app: tuple[TestClient, SessionTokenService, FastAPI],
) -> None:
    client, sessions, _ = test_app
    headers = auth_header(sessions, 101, "Alice")
    wishlist_id = client.post("/api/wishlists", json={"name": "Miravia"}, headers=headers).json()[
        "id"
    ]
    items_url = f"/api/wishlists/{wishlist_id}/items"
    link = "https://miravia.es/p/x-i123456.html"
    item = client.post(items_url, json={"title": "Wish", "link": link}, headers=headers).json()
    url = f"/web/wishlists/{wishlist_id}/items/{item['id']}/edit"
    fields = {"title": "Renamed", "link": link}
    hx_headers = headers | {"HX-Request": "true"}
    response = client.post(url, data=fields, headers=hx_headers)
    assert response.status_code == 200
    assert client.get(f"{items_url}/{item['id']}", headers=headers).json()["currency"] is None
    response = client.post(url, data=fields | {"price": "12.34"}, headers=hx_headers)
    assert response.status_code == 400
    assert client.get(f"{items_url}/{item['id']}", headers=headers).json()["price"] is None
