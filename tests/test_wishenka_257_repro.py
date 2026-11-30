"""Failing repro tests for WISHENKA-257: outbox retention indexes and updated_at stamping."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event

from tests.receipt_support import (
    GIFTER_ID,
    app_env,
    bearer,
    db_path_of,
    open_store,
    sql_exec,
    sql_rows,
)
from tests.test_wishenka_219_repro import _complete_url, _seed
from wishenka.config import Settings
from wishenka.notices.store import NoticeStore

pytestmark = pytest.mark.timeout(30)


def _capture_purge_queries(
    store: Any,
) -> list[tuple[str, Any]]:
    """Attach a listener capturing DELETE statements executed during _purge_batch."""
    captured: list[tuple[str, Any]] = []

    def _before_execute(
        conn: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        if statement.lstrip().upper().startswith("DELETE FROM "):
            captured.append((statement, parameters))

    event.listen(store.engine.sync_engine, "before_cursor_execute", _before_execute)
    return captured


def _explain_details(db: Path, statement: str, parameters: Any) -> list[str]:
    """Return EXPLAIN QUERY PLAN detail lines for a captured SQL statement."""
    rows = sql_rows(db, f"EXPLAIN QUERY PLAN {statement}", parameters)
    return [str(row["detail"]) for row in rows]


def _index_columns(db: Path, table: str) -> dict[str, list[str]]:
    """Return mapping of index name -> ordered column names for a SQLite table."""
    indexes: dict[str, list[str]] = {}
    for idx_row in sql_rows(db, f"PRAGMA index_list('{table}')"):
        name = str(idx_row["name"])
        cols = [
            str(col["name"])
            for col in sorted(
                sql_rows(db, f"PRAGMA index_info('{name}')"),
                key=lambda r: int(r["seqno"]),
            )
        ]
        indexes[name] = cols
    return indexes


async def test_notification_outbox_purge_uses_status_updated_index(tmp_path: Path) -> None:
    """notification_outbox has (status, updated_at) index and _purge_batch DELETE uses it."""
    db = tmp_path / "notif_plan.db"
    async with open_store(db) as store:
        settings = Settings(database_url=f"sqlite+aiosqlite:///{db}")
        notice_store = NoticeStore(store, settings)
        captured = _capture_purge_queries(store)

        await notice_store._purge_batch(
            threshold_iso="2030-01-01T00:00:00+00:00",
            reminder_cutoff=1_893_456_000,
            today_utc="2030-01-08",
            batch_size=100,
            purge_receipts=True,
            purge_reminders=False,
        )

    indexes = _index_columns(db, "notification_outbox")
    matching_indexes = [name for name, cols in indexes.items() if cols == ["status", "updated_at"]]
    assert matching_indexes, f"Expected (status, updated_at) index, found: {indexes}"

    notif_queries = [(sql, params) for sql, params in captured if "notification_outbox" in sql]
    assert len(notif_queries) == 1
    sql, params = notif_queries[0]
    details = _explain_details(db, sql, params)
    joined = "\n".join(details)

    assert any(idx in joined for idx in matching_indexes), f"Unexpected plan:\n{joined}"
    assert "updated_at<?" in joined, f"Expected range seek on updated_at:\n{joined}"
    assert "idx_notice_outbox_due" not in joined, f"Must not use due index:\n{joined}"
    assert "SCAN notification_outbox" not in joined, f"Must not full-scan:\n{joined}"


async def test_reminder_outbox_purge_uses_status_updated_range_seek(tmp_path: Path) -> None:
    """_purge_batch reminder_outbox DELETE uses idx_reminder_outbox_status_updated range seek."""
    db = tmp_path / "reminder_plan.db"
    async with open_store(db) as store:
        settings = Settings(database_url=f"sqlite+aiosqlite:///{db}")
        notice_store = NoticeStore(store, settings)
        captured = _capture_purge_queries(store)

        await notice_store._purge_batch(
            threshold_iso="2030-01-01T00:00:00+00:00",
            reminder_cutoff=1_893_456_000,
            today_utc="2030-01-08",
            batch_size=100,
            purge_receipts=False,
            purge_reminders=True,
        )

    reminder_queries = [(sql, params) for sql, params in captured if "reminder_outbox" in sql]
    assert len(reminder_queries) == 1
    sql, params = reminder_queries[0]
    assert "COALESCE" not in sql.upper(), f"COALESCE blocks range seek in SQL: {sql}"

    details = _explain_details(db, sql, params)
    joined = "\n".join(details)
    assert "idx_reminder_outbox_status_updated" in joined, f"Unexpected plan:\n{joined}"
    assert "updated_at<?" in joined, f"Expected range seek on updated_at:\n{joined}"


def test_skip_updates_stamp_updated_at(tmp_path: Path) -> None:
    """Completing a promise stamps updated_at when skipping outbox rows."""
    stale_iso = "2020-01-01T00:00:00+00:00"
    stale_epoch = 1

    with app_env(tmp_path, name="skip_stamp.db") as (client, sessions, app):
        wishlist, item, reservation, _ = _seed(app)
        db = db_path_of(app)

        sql_exec(
            db,
            "UPDATE notification_outbox SET updated_at=? WHERE wish_item_id=? AND giver_user_id=?",
            (stale_iso, item, GIFTER_ID),
        )
        sql_exec(
            db,
            "INSERT INTO reminder_outbox "
            "(occurrence_key, kind, user_id, item_id, revision, event_date, "
            "status, attempts, next_attempt_at, updated_at) "
            "VALUES ('receipt_inc:test', 'receipt_increased', ?, ?, 1, '2030-01-01', "
            "'pending', 0, ?, ?)",
            (GIFTER_ID, item, int(datetime(2030, 1, 1, tzinfo=UTC).timestamp()), stale_epoch),
        )

        response = client.post(
            _complete_url(wishlist, item, reservation),
            headers=bearer(sessions, GIFTER_ID),
        )
        assert response.status_code == 200

        notif_rows = sql_rows(
            db,
            "SELECT status, updated_at FROM notification_outbox "
            "WHERE wish_item_id=? AND giver_user_id=?",
            (item, GIFTER_ID),
        )
        assert len(notif_rows) == 1
        assert notif_rows[0]["status"] == "skipped"
        assert str(notif_rows[0]["updated_at"]) > stale_iso

        reminder_rows = sql_rows(
            db,
            "SELECT status, updated_at FROM reminder_outbox "
            "WHERE item_id=? AND user_id=? AND kind='receipt_increased'",
            (item, GIFTER_ID),
        )
        assert len(reminder_rows) == 1
        assert reminder_rows[0]["status"] == "skipped"
        assert int(reminder_rows[0]["updated_at"]) > stale_epoch
