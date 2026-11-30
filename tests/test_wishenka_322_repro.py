"""Regression checks for idempotent wishlist creation retries."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from wishenka.auth.session import SessionTokenService
from wishenka.config import Settings
from wishenka.web.app import create_app

pytestmark = pytest.mark.timeout(30)


@pytest.fixture
def client_and_headers(tmp_path: Path) -> Iterator[tuple[TestClient, dict[str, str]]]:
    """Run the real API with an authenticated owner and an isolated database."""
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'idempotent-create.db'}",
        secret_key="test-secret",
    )
    token = SessionTokenService(settings.secret_key).create_token(101, "Owner")
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "create-retry-322"}
    with TestClient(create_app(settings)) as client:
        yield client, headers


def test_create_retry_replays_original_response_and_creates_one_list(
    client_and_headers: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = client_and_headers
    payload = {"name": "Birthday", "description": "Gifts"}

    first = client.post("/api/wishlists", json=payload, headers=headers)
    retry = client.post("/api/wishlists", json=payload, headers=headers)
    assert first.status_code == retry.status_code == 201
    assert retry.json() == first.json(), "retry must return the original created wishlist"
    lists = client.get("/api/wishlists", headers=headers)
    assert lists.status_code == 200
    assert [row["id"] for row in lists.json()] == [first.json()["id"]]


def test_create_same_key_with_changed_payload_is_conflict(
    client_and_headers: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = client_and_headers
    first = client.post("/api/wishlists", json={"name": "Birthday"}, headers=headers)
    assert first.status_code == 201

    conflict = client.post("/api/wishlists", json={"name": "Holiday"}, headers=headers)
    assert conflict.status_code == 409
    lists = client.get("/api/wishlists", headers=headers)
    assert lists.status_code == 200
    assert [row["id"] for row in lists.json()] == [first.json()["id"]]


def test_create_keys_are_isolated_between_accounts_and_legacy_requests(
    client_and_headers: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = client_and_headers
    other_token = SessionTokenService("test-secret").create_token(202, "Other")
    other = {
        "Authorization": f"Bearer {other_token}",
        "Idempotency-Key": headers["Idempotency-Key"],
    }
    first = client.post("/api/wishlists", json={"name": "One"}, headers=headers)
    second = client.post("/api/wishlists", json={"name": "Two"}, headers=other)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    assert (
        client.post("/api/wishlists", json={"name": "One"}, headers=headers).json() == first.json()
    )
    legacy = {"Authorization": headers["Authorization"]}
    a = client.post("/api/wishlists", json={"name": "Legacy"}, headers=legacy)
    b = client.post("/api/wishlists", json={"name": "Legacy"}, headers=legacy)
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] != b.json()["id"]
    invalid = {**legacy, "Idempotency-Key": "bad key"}
    assert (
        client.post("/api/wishlists", json={"name": "Invalid"}, headers=invalid).status_code == 400
    )


def test_concurrent_create_retries_share_one_result(
    client_and_headers: tuple[TestClient, dict[str, str]],
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    client, headers = client_and_headers
    barrier = Barrier(2, timeout=5)

    def create():
        barrier.wait()
        return client.post("/api/wishlists", json={"name": "Concurrent"}, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(create) for _ in range(2)]
        responses = [future.result(timeout=15) for future in futures]
    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()
    lists = client.get("/api/wishlists", headers=headers).json()
    assert [row["id"] for row in lists] == [responses[0].json()["id"]]


def test_record_write_failure_rolls_back_creation(
    client_and_headers: tuple[TestClient, dict[str, str]],
) -> None:
    from sqlalchemy import event

    client, headers = client_and_headers
    engine = cast(FastAPI, client.app).state.wishlist_store.engine.sync_engine

    def fail_record_write(conn, cursor, statement, parameters, context, executemany):
        if "INSERT OR REPLACE INTO wl_idempotency_records" in statement:
            raise RuntimeError("simulated record failure")

    event.listen(engine, "before_cursor_execute", fail_record_write)
    try:
        with pytest.raises(RuntimeError, match="simulated record failure"):
            client.post("/api/wishlists", json={"name": "Rollback"}, headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", fail_record_write)
    assert client.get("/api/wishlists", headers=headers).json() == []
    retry = client.post("/api/wishlists", json={"name": "Rollback"}, headers=headers)
    assert retry.status_code == 201
    assert len(client.get("/api/wishlists", headers=headers).json()) == 1


def test_expired_key_may_be_reused_and_equivalent_dates_replay(
    client_and_headers: tuple[TestClient, dict[str, str]],
) -> None:
    import sqlite3

    client, headers = client_and_headers
    first = client.post(
        "/api/wishlists",
        json={"name": "Event", "event_date": "2030-01-01T12:00:00Z"},
        headers=headers,
    )
    same = client.post(
        "/api/wishlists",
        json={"event_date": "2030-01-01T12:00:00+00:00", "name": "Event"},
        headers=headers,
    )
    assert first.status_code == same.status_code == 201
    assert first.json() == same.json()
    database = cast(FastAPI, client.app).state.wishlist_store.engine.url.database
    assert database is not None
    with sqlite3.connect(database) as conn:
        conn.execute(
            "UPDATE wl_idempotency_records SET expires_at = ?", ("2000-01-01T00:00:00+00:00",)
        )
    new = client.post("/api/wishlists", json={"name": "New"}, headers=headers)
    assert new.status_code == 201
    assert new.json()["id"] != first.json()["id"]


def test_create_idempotency_replay_and_conflict_logs_without_leaking_key_or_payload(
    client_and_headers: tuple[TestClient, dict[str, str]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging

    client, headers = client_and_headers
    secret_name = "SecretBirthday322"
    secret_desc = "SecretDesc322"
    conflict_name = "ConflictHoliday322"
    raw_key = headers["Idempotency-Key"]

    with caplog.at_level(logging.INFO, logger="wishenka.web.wishlists"):
        caplog.clear()
        first = client.post(
            "/api/wishlists",
            json={"name": secret_name, "description": secret_desc},
            headers=headers,
        )
        replay = client.post(
            "/api/wishlists",
            json={"name": secret_name, "description": secret_desc},
            headers=headers,
        )
        conflict = client.post(
            "/api/wishlists",
            json={"name": conflict_name},
            headers=headers,
        )

    assert first.status_code == replay.status_code == 201
    assert conflict.status_code == 409

    records = [r for r in caplog.records if r.name == "wishenka.web.wishlists"]
    created = [r for r in records if getattr(r, "event", None) == "wishlist_created"]
    committed = [r for r in records if getattr(r, "event", None) == "wishlist_mutation_committed"]
    replays = [r for r in records if getattr(r, "event", None) == "idempotency_replay_hit"]
    conflicts = [r for r in records if getattr(r, "event", None) == "wishlist_idempotency_conflict"]

    assert len(created) == 1
    assert len(committed) == 1
    assert len(replays) == 1
    assert replays[0].levelno == logging.INFO
    assert replays[0].__dict__["operation"] == "create_wishlist"
    assert replays[0].__dict__["response_status"] == 201
    assert len(conflicts) == 1
    assert conflicts[0].levelno == logging.WARNING
    assert conflicts[0].__dict__["reason"] == "idempotency_conflict"
    assert conflicts[0].__dict__["operation"] == "create_wishlist"

    for record in records:
        rendered = f"{record.getMessage()} {record.args!r} {vars(record)}"
        for secret in (raw_key, secret_name, secret_desc, conflict_name):
            assert secret not in rendered
