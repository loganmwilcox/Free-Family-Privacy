"""Join the privacy operations and reply handling branches

Both branches extended b4c9d2e8f1a3 separately. Keeping each revision and joining them
lets an installation that ran either branch upgrade without repeating or skipping one.

Revision ID: e8b2f6a9c4d3
Revises: c5d1a7f3e920, d47014d4c1ab
"""

revision = "e8b2f6a9c4d3"
down_revision = ("c5d1a7f3e920", "d47014d4c1ab")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
