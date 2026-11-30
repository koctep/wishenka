# WISHENKA-346: Enforce Wishlist Access Rules in Notification Queries for Favorited Lists

## Research

1. **Favorites Access Model (`wishenka/wishlists/repository.py`, `wishenka/wishlists/db_models.py`):**
   - `WishlistFavoriteRow` (`wl_favorites`) stores `(user_id, wishlist_id, created_at)`.
   - `ShareAccessRow` (`wl_share_access`) stores `(user_id, wishlist_id, public_token, granted_at)` with index `idx_wl_share_access_wishlist(wishlist_id)`.
   - `WishlistRow` (`wl_lists`) stores `owner_id`, `status` (`'active'`, `'archived'`, `'deleted'`), `public_token`, `event_date`, `is_collaborative`. Note: `wl_lists` does not have `recipient_user_id` (only `wl_items` has `recipient_user_id` for item-level surprise exclusions).
   - `WishlistRepository.list_favorite_ids` and `list_favorite_wishlist_ids` (`wishenka/wishlists/repository.py:993-1038`) define valid favorite access as:
     - `l.status != 'deleted'`
     - `l.owner_id != :uid`
     - `EXISTS (SELECT 1 FROM wl_members m WHERE m.wishlist_id = f.wishlist_id AND m.user_id = :uid) OR EXISTS (SELECT 1 FROM wl_share_access sa WHERE sa.wishlist_id = f.wishlist_id AND sa.user_id = :uid AND sa.public_token = l.public_token)`.

2. **Origin of Task (`ai-tasks/WISHENKA-302/60-tech-debt.md`):**
   - `WISHENKA-302` implemented eager cleanup of `wl_favorites` on `remove_member`, `regenerate_public_token`, `restore_deleted_wishlist`, and `transfer_ownership`, but noted in `60-tech-debt.md` (Shortcut #3) that `wishenka/notices/preferences.py`, `wishenka/notices/reminders.py`, and `wishenka/notices/scheduler.py` still query `wl_favorites` without checking `wl_members` or `wl_share_access`.

3. **Current `wl_favorites` Query Sites in `wishenka/notices/`:**
   - **`wishenka/notices/preferences.py` (`NotificationPreferencesStore`):**
     - `_fetch_accessible_wishlist_meta` (lines 104–133, used by `get_wishlist_preferences` and `update_wishlist_overrides`): checks `l.status IN ('active', 'archived')` and `l.owner_id = :uid OR EXISTS(wl_members) OR EXISTS(wl_favorites)` without verifying `wl_members` or `wl_share_access`.
     - `list_accessible_wishlists_with_preferences` (lines 222–263): same unguarded `OR EXISTS(wl_favorites)` predicate.
   - **`wishenka/notices/reminders.py`:**
     - `_event_authorized` (lines 96–164): returns `True` immediately for `kind in ("list", "birthday")` (line 150) and focuses on item-level reservation/receipt checks.
     - `_resolve_live_reminder_content` (lines 192–253): for non-birthday reminders, checks `l.status IN ('active', 'archived')` and `l.owner_id = :user OR EXISTS(wl_members) OR (:kind='list' AND EXISTS(SELECT 1 FROM wl_favorites f WHERE f.wishlist_id=l.id AND f.user_id=:user)) OR EXISTS(wl_reservations ...)`. Both `claim_reminder` (line 311) and `refresh_reminder` (line 419) call `_resolve_live_reminder_content` and skip/reject the reminder when it returns `None`.
   - **`wishenka/notices/scheduler.py` (`ReminderScheduler.run_once`):**
     - Lines 68–81: queries recipients for `wl_lists` with `status='active'` and upcoming `event_date` via:
       `SELECT owner_id AS user_id FROM wl_lists WHERE id=:id UNION SELECT user_id FROM wl_members WHERE wishlist_id=:id UNION SELECT user_id FROM wl_favorites WHERE wishlist_id=:id`.

4. **Existing Test Patterns:**
   - `tests/test_wishenka_34_preferences.py` and `tests/test_reminder_scan_paging.py` use `open_store(db)`, `seed_users`, `NotificationPreferencesStore`, `ReminderScheduler`, `claim_reminder`, and `refresh_reminder` with `pytestmark = pytest.mark.timeout(30)` on isolated SQLite databases in `tmp_path`.

## Implementation Plan

1. **Create Shared Access SQL Predicate Helper (`wishenka/notices/access.py`):**
   - Extract a single shared SQL helper module so `preferences.py`, `reminders.py`, and `scheduler.py` never duplicate the `wl_members` / `wl_share_access` access predicate.
2. **Update `wishenka/notices/preferences.py`:**
   - Replace the unguarded `EXISTS(SELECT 1 FROM wl_favorites ...)` in `_fetch_accessible_wishlist_meta` and `list_accessible_wishlists_with_preferences` with `accessible_favorite_exists_sql("l", ":uid")`.
3. **Update `wishenka/notices/reminders.py`:**
   - Replace the unguarded `EXISTS(SELECT 1 FROM wl_favorites ...)` in `_resolve_live_reminder_content` with `accessible_favorite_exists_sql("l", ":user")`.
   - This enforces the invariant in both `claim_reminder` (marks stale-favorite `list` rows `skipped`) and `refresh_reminder` (returns `None` before send).
4. **Update `wishenka/notices/scheduler.py`:**
   - Replace `SELECT user_id FROM wl_favorites WHERE wishlist_id=:id` in `ReminderScheduler.run_once` with a `JOIN wl_lists l ON l.id = f.wishlist_id` filtered by `l.status = 'active'` and `wishlist_access_via_grant_sql("l", "f.user_id")`.
5. **Add Comprehensive Positive & Negative Tests:**
   - Keep/extend `tests/test_wishenka_346_repro.py` to cover stale favorites (no member, no share access), rotated `public_token` (`sa.public_token != l.public_token`), valid member favorites, valid share-link favorites, and owner/member access without favorites across all three modules.

**Mandatory — Failing Repro (next Step 3):**
- **File:** `tests/test_wishenka_346_repro.py` (with `pytestmark = pytest.mark.timeout(30)`).
- **Setup:** Isolated SQLite DB in `tmp_path` via `open_store(db)` and `seed_users`, creating an active wishlist with an upcoming `event_date` and `public_token`, plus a non-owner user with a directly inserted `wl_favorites` row (and no `wl_members` row, and either no `wl_share_access` row or a `wl_share_access` row with an outdated `public_token`). No live external dependencies.
- **Assertions (red before fix, green after):**
  1. `NotificationPreferencesStore.list_accessible_wishlists_with_preferences(user_id)` returns `[]` (currently returns the wishlist).
  2. `NotificationPreferencesStore.get_wishlist_preferences(user_id, wl_id)` and `update_wishlist_overrides(user_id, wl_id, {"reminders": False})` return `None` (currently return `WishlistNotificationSummary`).
  3. `ReminderScheduler.run_once(now)` does not insert a `reminder_outbox` row for `user_id` (currently inserts a `'list'` row).
  4. `claim_reminder(...)` skips a pre-existing pending `'list'` outbox row for `user_id` and returns `None`, and `refresh_reminder(...)` returns `None` for a `'sending'` `'list'` outbox row for `user_id` (currently both return a `Reminder`).
- **Sequencing:** research (Step 2) → write red test `tests/test_wishenka_346_repro.py` and confirm failure (Step 3) → implement shared helper and update `preferences.py`, `reminders.py`, `scheduler.py` until green (Step 4).

## Architecture

### Module Diagram

```mermaid
flowchart TD
    Access["wishenka/notices/access.py<br/>(Shared SQL Predicates)"]
    Prefs["wishenka/notices/preferences.py<br/>(NotificationPreferencesStore)"]
    Sched["wishenka/notices/scheduler.py<br/>(ReminderScheduler)"]
    Rem["wishenka/notices/reminders.py<br/>(claim_reminder / refresh_reminder)"]
    DB[("SQLite: wl_lists, wl_members,<br/>wl_share_access, wl_favorites")]

    Prefs --> Access
    Sched --> Access
    Rem --> Access
    Prefs --> DB
    Sched --> DB
    Rem --> DB
```

### Module Responsibilities & Interfaces

1. **`wishenka/notices/access.py` (New Shared Helper Module):**
   - `wishlist_access_via_grant_sql(list_alias: str = "l", user_expr: str = ":uid") -> str`:
     Returns the SQL predicate enforcing that `user_expr` holds either an active `wl_members` row or a `wl_share_access` row whose `public_token` matches `{list_alias}.public_token`:
     ```sql
     (EXISTS (SELECT 1 FROM wl_members m
              WHERE m.wishlist_id = {list_alias}.id AND m.user_id = {user_expr})
      OR EXISTS (SELECT 1 FROM wl_share_access sa
                 WHERE sa.wishlist_id = {list_alias}.id AND sa.user_id = {user_expr}
                   AND sa.public_token = {list_alias}.public_token))
     ```
   - `accessible_favorite_exists_sql(list_alias: str = "l", user_expr: str = ":uid") -> str`:
     Returns the SQL `EXISTS` predicate for a `wl_favorites` row backed by `wishlist_access_via_grant_sql(list_alias, user_expr)`:
     ```sql
     EXISTS (SELECT 1 FROM wl_favorites f
             WHERE f.wishlist_id = {list_alias}.id AND f.user_id = {user_expr}
               AND {wishlist_access_via_grant_sql(list_alias, user_expr)})
     ```
   - **Justification:** Centralizing the SQL fragment avoids drift between `preferences.py`, `reminders.py`, and `scheduler.py` while keeping each existing single-query SQL statement intact without extra DB roundtrips.

2. **`wishenka/notices/preferences.py`:**
   - `_fetch_accessible_wishlist_meta` and `list_accessible_wishlists_with_preferences` keep `l.status IN ('active', 'archived')` and `l.owner_id = :uid OR EXISTS(wl_members) OR {accessible_favorite_exists_sql('l', ':uid')}`.

3. **`wishenka/notices/reminders.py`:**
   - `_resolve_live_reminder_content` keeps `l.status IN ('active', 'archived')` (and `status == 'active'` check for `kind == 'list'`), `l.owner_id = :user`, `wl_members`, `wl_reservations`, and replaces the `wl_favorites` branch with `(:kind='list' AND {accessible_favorite_exists_sql('l', ':user')})`.

4. **`wishenka/notices/scheduler.py`:**
   - `ReminderScheduler.run_once` replaces `SELECT user_id FROM wl_favorites WHERE wishlist_id=:id` with:
     ```sql
     SELECT f.user_id FROM wl_favorites f
     JOIN wl_lists l ON l.id = f.wishlist_id
     WHERE f.wishlist_id = :id
       AND l.status = 'active'
       AND {wishlist_access_via_grant_sql('l', 'f.user_id')}
     ```

## Q&A

- **Q**: Why check `sa.public_token = l.public_token` instead of just `EXISTS(SELECT 1 FROM wl_share_access ...)`?
  - **A**: Share-link rotation updates `wl_lists.public_token`. Matching `sa.public_token = l.public_token` ensures that even if a stale `wl_share_access` row from an old token remains alongside a stale `wl_favorites` row, access is still denied (matching `WishlistRepository.list_favorite_ids`).
- **Q**: Why update `_resolve_live_reminder_content` in `reminders.py` rather than adding a separate query in `_event_authorized`?
  - **A**: `_resolve_live_reminder_content` already queries `wl_lists l` and checks `wl_owner`, `wl_members`, `wl_favorites`, and `wl_reservations` in one statement, and is called by both `claim_reminder` and `refresh_reminder`. Updating it in place preserves single-query efficiency and covers both claim-time and pre-send refresh-time checks.
