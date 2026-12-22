"""Track the spam folder position and alerts that still have to go out

Revision ID: c5d1a7f3e920
Revises: b4c9d2e8f1a3
Create Date: 2026-12-22 02:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5d1a7f3e920"
down_revision: Union[str, Sequence[str], None] = "b4c9d2e8f1a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("mailboxes") as batch:
        batch.add_column(sa.Column("spam_validity", sa.BigInteger(), nullable=True))
        batch.add_column(
            sa.Column("spam_cursor", sa.BigInteger(), nullable=False, server_default="0")
        )
    with op.batch_alter_table("notification_configs") as batch:
        batch.add_column(sa.Column("owed", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(
            sa.Column("urgent", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("notification_configs") as batch:
        batch.drop_column("urgent")
        batch.drop_column("owed")
    with op.batch_alter_table("mailboxes") as batch:
        batch.drop_column("spam_cursor")
        batch.drop_column("spam_validity")
