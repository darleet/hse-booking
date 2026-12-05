"""Add hotel ownership and soft deletion"""

import json

import sqlalchemy as sa
from alembic import context, op

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("hotels", sa.Column("owner_id", sa.BigInteger()))
    op.add_column(
        "hotels", sa.Column("deleted_at", sa.DateTime(timezone=True))
    )
    op.create_foreign_key(
        "fk_hotels_owner_id", "hotels", "users", ["owner_id"], ["id"]
    )
    args = context.get_x_argument(as_dictionary=True)
    for hotel, owner in json.loads(args.get("hotel_owners", "{}")).items():
        op.execute(
            sa.text(
                "UPDATE hotels SET owner_id=:owner WHERE id=:hotel"
            ).bindparams(owner=int(owner), hotel=int(hotel))
        )
    if not context.is_offline_mode() and op.get_bind().scalar(
        sa.text("SELECT EXISTS(SELECT FROM hotels WHERE owner_id IS NULL)")
    ):
        raise RuntimeError(
            "Укажите владельцев через -x hotel_owners='{\"1\":2}'"
        )
    op.execute("""DELETE FROM hotel_managers m USING hotels h
                  WHERE m.hotel_id=h.id AND m.user_id=h.owner_id""")
    op.alter_column("hotels", "owner_id", nullable=False)
    op.create_index("ix_hotels_owner_id", "hotels", ["owner_id"])


def downgrade() -> None:
    op.drop_column("hotels", "deleted_at")
    op.drop_column("hotels", "owner_id")
