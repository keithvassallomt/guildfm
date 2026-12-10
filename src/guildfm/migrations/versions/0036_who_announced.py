"""Who each announcement is down to: the admin who played or scheduled it, kept in the log of what
played, and the admin who last changed a scheduled one's words.

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-10 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("announcement_plays", schema=None) as batch_op:
        batch_op.add_column(sa.Column("played_by", sa.String(length=200), nullable=True))
    with op.batch_alter_table("announcements", schema=None) as batch_op:
        batch_op.add_column(sa.Column("edited_by", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_announcements_edited_by_users",
            "users",
            ["edited_by"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("announcements", schema=None) as batch_op:
        batch_op.drop_constraint("fk_announcements_edited_by_users", type_="foreignkey")
        batch_op.drop_column("edited_by")
    with op.batch_alter_table("announcement_plays", schema=None) as batch_op:
        batch_op.drop_column("played_by")
