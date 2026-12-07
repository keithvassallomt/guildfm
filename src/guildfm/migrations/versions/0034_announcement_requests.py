"""Announcement requests: announcements people ask the DJ for, which wait for an admin.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-04 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "announcement_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.Float(), nullable=False),
        sa.Column("asked", sa.String(length=1000), nullable=False),
        sa.Column("text", sa.String(length=600), nullable=False),
        sa.Column("sender", sa.String(length=40), nullable=False),
        sa.Column("dj_id", sa.Integer(), nullable=True),
        sa.Column("dj_name", sa.String(length=100), nullable=False),
        sa.Column("station", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("why", sa.String(length=200), nullable=False),
        sa.Column("handled_by", sa.String(length=40), nullable=False),
        sa.Column("sent_at", sa.Float(), nullable=True),
        sa.Column("message_id", sa.Integer(), nullable=True),
        sa.Column("clip", sa.String(length=200), nullable=True),
        sa.Column("read_by", sa.String(length=100), nullable=False),
        sa.Column("read_at", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["dj_id"], ["djs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["message_id"], ["chat_messages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("announcement_requests", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_announcement_requests_at"), ["at"], unique=False)
        batch_op.create_index(batch_op.f("ix_announcement_requests_state"), ["state"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_announcement_requests_user_id"), ["user_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("announcement_requests", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_announcement_requests_user_id"))
        batch_op.drop_index(batch_op.f("ix_announcement_requests_state"))
        batch_op.drop_index(batch_op.f("ix_announcement_requests_at"))
    op.drop_table("announcement_requests")
