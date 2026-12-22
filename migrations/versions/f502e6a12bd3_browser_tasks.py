"""Bind limited browser batches to existing sessions and tasks."""

import sqlalchemy as sa
from alembic import op

revision = "f502e6a12bd3"
down_revision = "f501a1b2c3d4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "browser_grants",
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("id", sa.String(), nullable=False, unique=True),
        sa.Column(
            "session_id",
            sa.String(64),
            sa.ForeignKey("web_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("digest", sa.String(), nullable=False, unique=True),
        sa.Column("expires", sa.BigInteger(), nullable=False),
        sa.Column("encrypted", sa.String(), nullable=False),
    )
    op.create_table(
        "browser_work",
        sa.Column(
            "task_id", sa.String(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("grant_id", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("lease_until", sa.BigInteger(), nullable=False),
        sa.Column("encrypted", sa.String(), nullable=False),
    )
    op.create_index("ix_browser_work_grant_id", "browser_work", ["grant_id"])


def downgrade():
    # Outstanding handoffs still need a person even after rollback.
    op.execute("UPDATE tasks SET reason='follow_up' WHERE id IN (SELECT task_id FROM browser_work)")
    op.drop_table("browser_work")
    op.drop_table("browser_grants")
