"""Isolate opt-out browser authority, live frames and encrypted storage."""

import sqlalchemy as sa
from alembic import op

revision = "f504c0de0002"
down_revision = "f503c0de0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "web_visits",
        sa.Column(
            "profile_id",
            sa.String(),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("site", sa.String(), primary_key=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("until", sa.BigInteger(), nullable=False),
        sa.Column("encrypted", sa.String(), nullable=False),
        sa.Column("transient", sa.String()),
        sa.Column("storage", sa.String()),
    )


def downgrade():
    op.drop_table("web_visits")
