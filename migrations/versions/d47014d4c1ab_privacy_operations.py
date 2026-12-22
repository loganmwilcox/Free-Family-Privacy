"""Private catalog baselines, evidence and session-bound local assistant access."""

import sqlalchemy as sa
from alembic import op

revision = "d47014d4c1ab"
down_revision = "b4c9d2e8f1a3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "catalog_baselines",
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("encrypted", sa.String(), nullable=False),
    )
    op.create_table(
        "case_captures",
        sa.Column(
            "case_id", sa.String(), sa.ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("phase", sa.String(), primary_key=True),
        sa.Column("at", sa.BigInteger(), nullable=False),
        sa.Column("encrypted", sa.String(), nullable=False),
    )
    op.create_table(
        "assistant_grants",
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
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


def downgrade():
    op.drop_table("assistant_grants")
    op.drop_table("case_captures")
    op.drop_table("catalog_baselines")
