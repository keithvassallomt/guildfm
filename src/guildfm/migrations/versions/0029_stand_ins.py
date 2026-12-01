"""Stand-ins: who covers for a DJ with an ElevenLabs voice, in an OpenAI one, while ElevenLabs
is out of credits.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-01 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("djs", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "stand_in",
                sa.Enum("male", "female", name="standin", native_enum=False, length=16),
                nullable=False,
                server_default="male",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("djs", schema=None) as batch_op:
        batch_op.drop_column("stand_in")
