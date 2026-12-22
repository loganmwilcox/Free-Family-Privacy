"""Add disposable adult invites, checklist grants and private DROP filings."""

import sqlalchemy as sa
from alembic import op

revision = "f505c0de0003"
down_revision = "f504c0de0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "household_invites",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "issuer_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("digest", sa.String(), unique=True, nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "household_mandates",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "manager_profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("revocation_digest", sa.String(), unique=True, nullable=False),
        sa.Column("granted_at", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("profile_id", "manager_profile_id"),
    )
    op.create_table(
        "drop_filings",
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("revision", sa.String(), nullable=False),
        sa.Column("encrypted", sa.String(), nullable=False),
    )


def downgrade():
    # Prior versions cannot render these task reasons.
    op.execute("DELETE FROM tasks WHERE kind IN ('drop_check_45', 'drop_verify_90')")
    op.drop_table("drop_filings")
    op.drop_table("household_mandates")
    op.drop_table("household_invites")
