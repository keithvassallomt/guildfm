"""Listener messages: shout-outs sent through Talk to the DJ, for the DJ to read out.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-04 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "listener_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.Float(), nullable=False),
        sa.Column("text", sa.String(length=1000), nullable=False),
        sa.Column("gist", sa.String(length=300), nullable=False),
        sa.Column("sender", sa.String(length=40), nullable=False),
        sa.Column("named", sa.Boolean(), nullable=False),
        sa.Column("station_id", sa.Integer(), nullable=True),
        sa.Column("station", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("why", sa.String(length=200), nullable=False),
        sa.Column("clip", sa.String(length=200), nullable=True),
        sa.Column("for_key", sa.String(length=300), nullable=True),
        sa.Column("dj_name", sa.String(length=100), nullable=False),
        sa.Column("read_at", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["station_id"], ["stations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("listener_messages", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_listener_messages_at"), ["at"], unique=False)
        batch_op.create_index(batch_op.f("ix_listener_messages_state"), ["state"], unique=False)
        batch_op.create_index(batch_op.f("ix_listener_messages_user_id"), ["user_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("listener_messages", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_listener_messages_user_id"))
        batch_op.drop_index(batch_op.f("ix_listener_messages_state"))
        batch_op.drop_index(batch_op.f("ix_listener_messages_at"))
    op.drop_table("listener_messages")
