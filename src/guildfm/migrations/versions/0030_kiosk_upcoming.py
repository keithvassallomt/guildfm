"""The kiosk's thumbs down on the playlist's or station's upcoming songs: up to two a song,
counted with everyone's, kept apart since each person's counts only once.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-04 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("playback_source", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("kiosk_downvotes", sa.JSON(), nullable=False, server_default="{}")
        )


def downgrade() -> None:
    with op.batch_alter_table("playback_source", schema=None) as batch_op:
        batch_op.drop_column("kiosk_downvotes")
