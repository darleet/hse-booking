"""prevent_overlapping_bookings"""

from alembic import op

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION btree_gist")
    op.execute("""
        ALTER TABLE bookings
        ADD CONSTRAINT ex_bookings_room_dates EXCLUDE USING gist (
            room_id WITH =,
            daterange(check_in, check_out, '[)') WITH &&
        ) WHERE (status IN ('pending', 'confirmed'))
    """)


def downgrade() -> None:
    op.drop_constraint("ex_bookings_room_dates", "bookings")
    op.execute("DROP EXTENSION btree_gist")
