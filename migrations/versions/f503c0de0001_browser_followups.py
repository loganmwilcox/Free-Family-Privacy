"""Separate one-use removal mail and dated observations from interactive grants."""

import sqlalchemy as sa
from alembic import op

revision = "f503c0de0001"
down_revision = "f502e6a12bd3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "browser_followups",
        sa.Column(
            "task_id", sa.String(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("encrypted", sa.String(), nullable=False),
        sa.Column("handle", sa.String(), nullable=True),
    )


def downgrade():
    op.drop_table("browser_followups")
