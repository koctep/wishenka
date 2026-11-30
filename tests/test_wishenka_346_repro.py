"""Failing repro tests for WISHENKA-346: stale wl_favorites access in notices."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.receipt_support import (
    GIFTER_ID,
    OTHER_GIFTER_ID,
    OWNER,
    OWNER_ID,
    STRANGER_ID,
    TEST_BOT_TOKEN,
    open_store,
    seed_users,
    sql_exec,
)
from wishenka.config import Settings
from wishenka.notices.preferences import NotificationPreferencesStore
from wishenka.notices.reminders import Reminder, claim_reminder, refresh_reminder
from wishenka.notices.scheduler import ReminderScheduler
from wishenka.wishlists.service import WishlistService

pytestmark = pytest.mark.timeout(30)


async def _seed_wishlist_with_stale_and_valid_favorites(db: Path) -> tuple[int, str]:
    """Seed a wishlist with stale, rotated-token, and valid favorites."""
    async with open_store(db) as store:
        seed_users(db, OWNER_ID, GIFTER_ID, OTHER_GIFTER_ID, STRANGER_ID)
        for uid, name in (
            (OWNER_ID, "Owner"),
            (GIFTER_ID, "Gifter"),
            (OTHER_GIFTER_ID, "OtherGifter"),
            (STRANGER_ID, "Stranger"),
        ):
            sql_exec(
                db,
                "INSERT OR IGNORE INTO users (telegram_id, first_name, created_at, updated_at) "
                "VALUES (?, ?, '2026-01-01', '2026-01-01')",
                (uid, name),
            )
            sql_exec(
                db,
                "INSERT OR REPLACE INTO bot_destinations (user_id, chat_id, active) "
                "VALUES (?, ?, 1)",
                (uid, uid),
            )

        wl = await WishlistService(store).create_wishlist(
            owner=OWNER,
            title="Birthday Wishlist",
            event_date=datetime(2030, 3, 8, tzinfo=UTC),
        )

        # STRANGER_ID: stale wl_favorites row with no wl_members and no wl_share_access
        sql_exec(
            db,
            "INSERT INTO wl_favorites (user_id, wishlist_id, created_at) VALUES (?, ?, ?)",
            (STRANGER_ID, wl.id, "2026-01-01T00:00:00Z"),
        )

        # OTHER_GIFTER_ID: stale wl_favorites + outdated wl_share_access.public_token
        sql_exec(
            db,
            "INSERT INTO wl_favorites (user_id, wishlist_id, created_at) VALUES (?, ?, ?)",
            (OTHER_GIFTER_ID, wl.id, "2026-01-01T00:00:00Z"),
        )
        sql_exec(
            db,
            "INSERT INTO wl_share_access (user_id, wishlist_id, public_token, granted_at) "
            "VALUES (?, ?, ?, ?)",
            (OTHER_GIFTER_ID, wl.id, "stale-rotated-token", "2026-01-01T00:00:00Z"),
        )

        # GIFTER_ID: valid wl_favorites + matching wl_share_access.public_token
        sql_exec(
            db,
            "INSERT INTO wl_favorites (user_id, wishlist_id, created_at) VALUES (?, ?, ?)",
            (GIFTER_ID, wl.id, "2026-01-01T00:00:00Z"),
        )
        sql_exec(
            db,
            "INSERT INTO wl_share_access (user_id, wishlist_id, public_token, granted_at) "
            "VALUES (?, ?, ?, ?)",
            (GIFTER_ID, wl.id, wl.public_token, "2026-01-01T00:00:00Z"),
        )

        return wl.id, wl.public_token


async def test_preferences_store_excludes_stale_favorites(tmp_path: Path) -> None:
    """NotificationPreferencesStore must exclude stale favorites without active grant."""
    db = tmp_path / "prefs-stale-fav.db"
    wl_id, _ = await _seed_wishlist_with_stale_and_valid_favorites(db)

    async with open_store(db) as store:
        prefs = NotificationPreferencesStore(store.engine)

        # Valid share-access favorite remains accessible
        valid_lists = await prefs.list_accessible_wishlists_with_preferences(GIFTER_ID)
        assert [item.id for item in valid_lists] == [wl_id]

        # Stale favorite (no member, no share_access) is excluded
        assert await prefs.list_accessible_wishlists_with_preferences(STRANGER_ID) == []
        assert await prefs.get_wishlist_preferences(STRANGER_ID, wl_id) is None
        assert (
            await prefs.update_wishlist_overrides(STRANGER_ID, wl_id, {"reminders": False}) is None
        )

        # Stale favorite with rotated public_token is also excluded
        assert await prefs.list_accessible_wishlists_with_preferences(OTHER_GIFTER_ID) == []
        assert await prefs.get_wishlist_preferences(OTHER_GIFTER_ID, wl_id) is None
        assert (
            await prefs.update_wishlist_overrides(OTHER_GIFTER_ID, wl_id, {"reminders": False})
            is None
        )


async def test_scheduler_skips_stale_favorites(tmp_path: Path) -> None:
    """ReminderScheduler.run_once must not enqueue reminders for stale favorites."""
    db = tmp_path / "sched-stale-fav.db"
    wl_id, _ = await _seed_wishlist_with_stale_and_valid_favorites(db)
    now = int(datetime(2030, 3, 1, tzinfo=UTC).timestamp())
    settings = Settings(bot_token=TEST_BOT_TOKEN, database_url=f"sqlite+aiosqlite:///{db}")

    async with open_store(db) as store:
        await ReminderScheduler(store, settings).run_once(now)

    with sqlite3.connect(db) as conn:
        rows = conn.execute(
            "SELECT user_id FROM reminder_outbox WHERE kind='list' AND list_id=? ORDER BY user_id",
            (wl_id,),
        ).fetchall()
    recipients = [row[0] for row in rows]
    assert recipients == [OWNER_ID, GIFTER_ID]
    assert STRANGER_ID not in recipients
    assert OTHER_GIFTER_ID not in recipients


async def test_claim_and_refresh_skip_stale_favorites(tmp_path: Path) -> None:
    """claim_reminder and refresh_reminder must reject/skip stale-favorite list reminders."""
    db = tmp_path / "claim-refresh-stale-fav.db"
    wl_id, _ = await _seed_wishlist_with_stale_and_valid_favorites(db)
    now = int(datetime(2030, 3, 1, tzinfo=UTC).timestamp())

    # Pending outbox rows: stale favorite (STRANGER_ID) and valid share-access favorite (GIFTER_ID)
    sql_exec(
        db,
        "INSERT INTO reminder_outbox "
        "(occurrence_key, kind, user_id, list_id, event_date, status, next_attempt_at, updated_at) "
        "VALUES (?, 'list', ?, ?, '2030-03-08', 'pending', ?, ?)",
        (f"list:{wl_id}:2030-03-08:7:{STRANGER_ID}", STRANGER_ID, wl_id, now - 10, now - 10),
    )
    sql_exec(
        db,
        "INSERT INTO reminder_outbox "
        "(occurrence_key, kind, user_id, list_id, event_date, status, next_attempt_at, updated_at) "
        "VALUES (?, 'list', ?, ?, '2030-03-08', 'pending', ?, ?)",
        (f"list:{wl_id}:2030-03-08:7:{GIFTER_ID}", GIFTER_ID, wl_id, now - 5, now - 5),
    )

    # Pre-seeded sending outbox row for refresh_reminder with stale favorite (OTHER_GIFTER_ID)
    sql_exec(
        db,
        "INSERT INTO reminder_outbox "
        "(id, occurrence_key, kind, user_id, list_id, event_date, status, "
        "next_attempt_at, claimed_at, claim_token, attempts, updated_at) "
        "VALUES (999, ?, 'list', ?, ?, '2030-03-08', 'sending', ?, ?, 'tok-stale', 1, ?)",
        (
            f"list:{wl_id}:2030-03-08:7:{OTHER_GIFTER_ID}",
            OTHER_GIFTER_ID,
            wl_id,
            now - 5,
            now - 5,
            now - 5,
        ),
    )

    async with open_store(db) as store:
        # claim_reminder should skip STRANGER_ID and claim GIFTER_ID
        claimed = await claim_reminder(store, now, lease=60, global_limit=20, chat_interval=1)
        assert claimed is not None
        assert claimed.chat_id == GIFTER_ID

        # refresh_reminder on valid claimed reminder succeeds
        refreshed_valid = await refresh_reminder(store, claimed, now)
        assert refreshed_valid is not None

        # refresh_reminder on stale-favorite sending row returns None
        stale_claim = Reminder(
            ident=999,
            claimed_at=now - 5,
            chat_id=OTHER_GIFTER_ID,
            body="Birthday Wishlist",
            attempt=1,
            claim_token="tok-stale",
        )
        assert await refresh_reminder(store, stale_claim, now) is None

    with sqlite3.connect(db) as conn:
        stranger_status = conn.execute(
            "SELECT status FROM reminder_outbox WHERE user_id=? AND list_id=?",
            (STRANGER_ID, wl_id),
        ).fetchone()
    assert stranger_status == ("skipped",)


async def test_owner_and_members_keep_access_and_reminders(tmp_path: Path) -> None:
    """Membership grants access with or without a favorite, and owner access remains intact."""
    db = tmp_path / "member-access.db"
    wl_id, _ = await _seed_wishlist_with_stale_and_valid_favorites(db)
    member, favorite_member = 606, 707
    seed_users(db, member, favorite_member)
    for user in (member, favorite_member):
        sql_exec(
            db,
            "INSERT INTO wl_members (wishlist_id, user_id, role, joined_at) "
            "VALUES (?, ?, 'member', '2026-01-01')",
            (wl_id, user),
        )
    sql_exec(
        db,
        "INSERT INTO wl_favorites (user_id, wishlist_id, created_at) VALUES (?, ?, ?)",
        (favorite_member, wl_id, "2026-01-01"),
    )
    now = int(datetime(2030, 3, 1, tzinfo=UTC).timestamp())
    settings = Settings(bot_token=TEST_BOT_TOKEN, database_url=f"sqlite+aiosqlite:///{db}")
    async with open_store(db) as store:
        prefs = NotificationPreferencesStore(store.engine)
        for user in (OWNER_ID, member, favorite_member):
            assert await prefs.get_wishlist_preferences(user, wl_id) is not None
            assert [
                item.id for item in await prefs.list_accessible_wishlists_with_preferences(user)
            ] == [wl_id]
        await ReminderScheduler(store, settings).run_once(now)
    with sqlite3.connect(db) as conn:
        recipients = {
            row[0]
            for row in conn.execute(
                "SELECT user_id FROM reminder_outbox WHERE kind='list' AND list_id=?", (wl_id,)
            )
        }
    assert {OWNER_ID, member, favorite_member} <= recipients
