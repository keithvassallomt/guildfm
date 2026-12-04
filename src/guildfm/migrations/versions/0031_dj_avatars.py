"""DJs' avatars: a face for each DJ, painted by OpenAI from their name, personality and an
optional look, and the look it was painted from.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-04 14:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("djs", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("look", sa.String(length=200), nullable=False, server_default="")
        )
        batch_op.add_column(sa.Column("art", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("art_for", sa.String(length=32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("djs", schema=None) as batch_op:
        batch_op.drop_column("art_for")
        batch_op.drop_column("art")
        batch_op.drop_column("look")
