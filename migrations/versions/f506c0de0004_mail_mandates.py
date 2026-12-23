"""Add separate, non-restorable authority for an exact delivery plan."""

import sqlalchemy as sa
from alembic import op

revision = "f506c0de0004"
down_revision = "f505c0de0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mail_mandates",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column(
            "manager_profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("revocation_digest", sa.String(), nullable=False, unique=True),
        sa.Column("granted_at", sa.BigInteger(), nullable=False),
        sa.Column("accepted_at", sa.BigInteger()),
        sa.Column("encrypted", sa.String(), nullable=False),
    )
    op.create_index("ix_mail_mandates_manager_profile_id", "mail_mandates", ["manager_profile_id"])


def downgrade():
    # Old readers cannot enforce an agent binding. Fail closed before dropping the link.
    op.execute(
        "UPDATE autopilot_grants SET enabled = false WHERE profile_id IN (SELECT profile_id FROM mail_mandates)"
    )
    op.execute(
        "UPDATE web_visits SET state = CASE WHEN state IN ('uncertain', 'submitted', 'admitted', "
        "'pending_mail', 'confirming', 'verification_email') THEN 'uncertain' ELSE 'stopped' END, "
        "transient = NULL, storage = NULL WHERE profile_id IN "
        "(SELECT profile_id FROM mail_mandates WHERE accepted_at IS NOT NULL)"
    )
    op.drop_table("mail_mandates")
