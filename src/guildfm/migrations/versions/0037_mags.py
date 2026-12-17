"""Mags, the station manager: each person's running chat, its messages and cards, and the record
of the changes Mags makes.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-17 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mags_chats",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("started_at", sa.Float(), nullable=False),
        sa.Column("last_at", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("mags_chats", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_mags_chats_user_id"), ["user_id"], unique=True)
    op.create_table(
        "mags_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("chat_id", sa.Integer(), nullable=False),
        sa.Column("at", sa.Float(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("text", sa.String(length=4000), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("card", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["chat_id"], ["mags_chats.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("mags_messages", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_mags_messages_chat_id"), ["chat_id"], unique=False)
    op.create_table(
        "mags_changes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("at", sa.Float(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("who", sa.String(length=80), nullable=False),
        sa.Column("asked", sa.String(length=300), nullable=False),
        sa.Column("kind", sa.String(length=5), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("call", sa.String(length=300), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("problem", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("mags_changes", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_mags_changes_at"), ["at"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("mags_changes", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mags_changes_at"))
    op.drop_table("mags_changes")
    with op.batch_alter_table("mags_messages", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mags_messages_chat_id"))
    op.drop_table("mags_messages")
    with op.batch_alter_table("mags_chats", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mags_chats_user_id"))
    op.drop_table("mags_chats")
