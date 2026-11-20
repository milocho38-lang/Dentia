"""Support opt-in professional titles and appointment confirmation links."""

import sqlalchemy as sa
from alembic import op

revision = "20261119_0060"
down_revision = "20261112_0059"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("odontologos", sa.Column("reminder_title", sa.String(4)))
    op.add_column("citas", sa.Column("confirmation_token_hash", sa.String(64)))
    op.add_column("citas", sa.Column("confirmation_expires_at", sa.DateTime(timezone=True)))
    op.create_unique_constraint("uq_citas_confirmation_token_hash", "citas", ["confirmation_token_hash"])


def downgrade() -> None:
    op.drop_constraint("uq_citas_confirmation_token_hash", "citas", type_="unique")
    op.drop_column("citas", "confirmation_expires_at")
    op.drop_column("citas", "confirmation_token_hash")
    op.drop_column("odontologos", "reminder_title")
