"""Disposable, owner-scoped public checks. All write holds stay in web_visits."""

import sqlalchemy as sa
from alembic import op

revision = "f507c0de0005"
down_revision = "f506c0de0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "inspection_runs",
        sa.Column(
            "profile_id",
            sa.String(),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("due", sa.BigInteger()),
        sa.Column("started", sa.BigInteger(), nullable=False),
        sa.Column("encrypted", sa.String(), nullable=False),
    )


def downgrade():
    op.drop_table("inspection_runs")
