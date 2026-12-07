"""Steering: a nudge to the station's picks from Talk to the DJ, kept on the source.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-04 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("playback_source", schema=None) as batch_op:
        batch_op.add_column(sa.Column("steering", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("playback_source", schema=None) as batch_op:
        batch_op.drop_column("steering")
