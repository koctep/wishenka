"""Add notification_outbox retention index and backfill reminder_outbox.updated_at.

Revision ID: add_outbox_retention_indexes
Revises: add_view_history_recorded_seq
"""

from alembic import op

revision = "add_outbox_retention_indexes"
down_revision = "add_view_history_recorded_seq"
branch_labels = None
depends_on = None
ROLLBACK_POLICY = "reversible"


def upgrade() -> None:
    """Create notification_outbox(status, updated_at) index and backfill NULL updated_at."""
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_notification_outbox_status_updated "
        "ON notification_outbox(status, updated_at)"
    )
    op.execute(
        """
        UPDATE reminder_outbox
        SET updated_at = COALESCE(claimed_at, next_attempt_at)
        WHERE updated_at IS NULL
        """
    )


def downgrade() -> None:
    """Drop notification_outbox retention index."""
    op.execute("DROP INDEX IF EXISTS idx_notification_outbox_status_updated")
