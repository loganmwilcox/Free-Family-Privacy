"""Short-lived local guardian records, separate from adult identity vaults."""

import sqlalchemy as sa
from alembic import op

revision = "f501a1b2c3d4"
down_revision = "e8b2f6a9c4d3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "dependents",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("encrypted", sa.Text(), nullable=False),
    )
    op.create_index("ix_dependents_profile_id", "dependents", ["profile_id"])


def downgrade():
    # There is no equivalent review route or task type in earlier releases.
    op.execute("DELETE FROM tasks WHERE kind = 'guardian_review'")
    op.drop_index("ix_dependents_profile_id", table_name="dependents")
    op.drop_table("dependents")
