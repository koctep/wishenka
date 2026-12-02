"""Allow an unknown currency without discarding related wishlist data."""

import logging

from alembic import context, op

revision = "allow_missing_currency"
down_revision = "add_outbox_retention_indexes"
branch_labels = None
depends_on = None
ROLLBACK_POLICY = "one-way"
logger = logging.getLogger("wishenka.wishlists.migrations")

_COLUMNS = (
    "id, wishlist_id, recipient_user_id, recipient_name, title, description, link, price, "
    "currency, quantity, received_quantity, image_url, store_name, store_icon_url, priority, "
    "category, is_archived, created_at, updated_at, display_order"
)
_CREATE = """CREATE TABLE wl_items_new (id INTEGER PRIMARY KEY, wishlist_id INTEGER NOT NULL
    REFERENCES wl_lists(id) ON DELETE CASCADE, recipient_user_id INTEGER,
    recipient_name TEXT, title TEXT NOT NULL, description TEXT, link TEXT, price INTEGER,
    currency TEXT DEFAULT 'RUB', quantity INTEGER NOT NULL DEFAULT 1,
    received_quantity INTEGER NOT NULL DEFAULT 0, image_url TEXT, store_name TEXT,
    store_icon_url TEXT, priority TEXT NOT NULL DEFAULT 'medium', category TEXT,
    is_archived INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    display_order INTEGER NOT NULL DEFAULT 0)"""
_INDEXES = (
    "CREATE INDEX idx_wl_items_wishlist ON wl_items(wishlist_id)",
    "CREATE INDEX idx_wl_items_recipient ON wl_items(recipient_user_id)",
    "CREATE INDEX idx_wl_items_order ON wl_items(wishlist_id, display_order)",
)


def upgrade() -> None:
    """Rebuild the parent with foreign keys disabled on the dedicated migration connection."""
    offline = context.is_offline_mode()
    if offline:
        op.execute("PRAGMA foreign_keys=OFF")
    else:
        conn = op.get_bind()
        if conn.exec_driver_sql("PRAGMA foreign_keys").scalar() != 0:
            raise RuntimeError("foreign key enforcement must be disabled before migration")
        if conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("foreign key violations prevent migration")
        indexes = conn.exec_driver_sql(
            "SELECT name, sql FROM sqlite_master WHERE type='index' "
            "AND tbl_name='wl_items' AND sql IS NOT NULL ORDER BY name"
        ).fetchall()
        tables = (
            conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            .scalars()
            .all()
        )
        references = {
            table: conn.exec_driver_sql("SELECT * FROM pragma_foreign_key_list(?)", (table,)).all()
            for table in tables
            if table not in {"wl_items", "alembic_version"}
        }
    op.execute(_CREATE)
    op.execute(f"INSERT INTO wl_items_new ({_COLUMNS}) SELECT {_COLUMNS} FROM wl_items")
    if not offline:
        old = conn.exec_driver_sql("SELECT COUNT(*) FROM wl_items").scalar()
        new = conn.exec_driver_sql("SELECT COUNT(*) FROM wl_items_new").scalar()
        if old != new:
            raise RuntimeError("wishlist item copy count mismatch")
    op.execute("DROP TABLE wl_items")
    op.execute("ALTER TABLE wl_items_new RENAME TO wl_items")
    for statement in _INDEXES:
        op.execute(statement)
    if offline:
        op.execute("PRAGMA foreign_key_check")
    else:
        current_indexes = conn.exec_driver_sql(
            "SELECT name, sql FROM sqlite_master WHERE type='index' "
            "AND tbl_name='wl_items' AND sql IS NOT NULL ORDER BY name"
        ).fetchall()
        if current_indexes != indexes:
            raise RuntimeError("wishlist item indexes changed during migration")
        for table, expected in references.items():
            actual = conn.exec_driver_sql(
                "SELECT * FROM pragma_foreign_key_list(?)", (table,)
            ).all()
            if actual != expected:
                raise RuntimeError("foreign key targets changed during migration")
        if conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("foreign key violations after migration")
        logger.info(
            "Applied migration %s: wl_items.currency is now nullable",
            revision,
            extra={"event": "wishlist_migration_applied", "revision": revision},
        )


def downgrade() -> None:
    """Require restoration of a pre-upgrade backup."""
    logger.warning(
        "Refusing one-way downgrade of revision %s",
        revision,
        extra={
            "event": "wishlist_migration_downgrade_refused",
            "revision": revision,
        },
    )
    raise NotImplementedError("Restore from a database backup instead of downgrading currency")
