"""Store the number of guests"""

import sqlalchemy as sa
from alembic import op

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "bookings",
        sa.Column(
            "guests_count",
            sa.SmallInteger(),
            nullable=False,
            server_default="1",
        ),
    )
    op.alter_column("bookings", "guests_count", server_default=None)
    op.create_check_constraint(
        "ck_bookings_guests_count", "bookings", "guests_count > 0"
    )


def downgrade() -> None:
    op.drop_column("bookings", "guests_count")
