"""create_initial_schema"""

import sqlalchemy as sa
from alembic import op

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hotels",
        sa.Column(
            "id", sa.BigInteger(), sa.Identity(always=False), nullable=False
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("country", sa.String(length=100), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hotels")),
    )
    op.create_index(op.f("ix_hotels_city"), "hotels", ["city"], unique=False)
    room_types = op.create_table(
        "room_types",
        sa.Column(
            "id", sa.BigInteger(), sa.Identity(always=False), nullable=False
        ),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_room_types")),
        sa.UniqueConstraint("code", name=op.f("uq_room_types_code")),
        sa.UniqueConstraint("name", name=op.f("uq_room_types_name")),
    )
    entries = [
        ("single", "Одноместный", "Одна односпальная кровать"),
        ("double", "Двухместный с одной кроватью", "Двуспальная кровать"),
        (
            "twin",
            "Двухместный с раздельными кроватями",
            "Две отдельные кровати",
        ),
        ("triple", "Трёхместный", "Три спальных места"),
        ("family", "Семейный", "Размещение взрослых с детьми"),
        ("studio", "Студия", "Общая жилая зона с мини-кухней"),
        ("suite", "Люкс", "Спальня и гостиная зона"),
        ("apartment", "Апартаменты", "Жильё с отдельной кухней и ванной"),
    ]
    op.bulk_insert(
        room_types,
        [
            dict(code=code, name=name, description=description)
            for code, name, description in entries
        ],
    )
    op.create_table(
        "users",
        sa.Column(
            "id", sa.BigInteger(), sa.Identity(always=False), nullable=False
        ),
        sa.Column("login", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("login", name=op.f("uq_users_login")),
    )
    op.create_table(
        "hotel_managers",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("hotel_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["hotels.id"],
            name=op.f("fk_hotel_managers_hotel_id"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_hotel_managers_user_id")
        ),
        sa.PrimaryKeyConstraint(
            "user_id", "hotel_id", name=op.f("pk_hotel_managers")
        ),
    )
    op.create_index(
        op.f("ix_hotel_managers_hotel_id"),
        "hotel_managers",
        ["hotel_id"],
        unique=False,
    )
    op.create_table(
        "rooms",
        sa.Column(
            "id", sa.BigInteger(), sa.Identity(always=False), nullable=False
        ),
        sa.Column("hotel_id", sa.BigInteger(), nullable=False),
        sa.Column("room_type_id", sa.BigInteger(), nullable=False),
        sa.Column("number", sa.String(length=20), nullable=False),
        sa.Column("floor", sa.SmallInteger(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("capacity", sa.SmallInteger(), nullable=False),
        sa.Column(
            "price_per_night",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "price_per_night > 0 AND price_per_night <> 'NaN'",
            name="ck_rooms_price",
        ),
        sa.CheckConstraint("capacity > 0", name="ck_rooms_capacity"),
        sa.ForeignKeyConstraint(
            ["hotel_id"], ["hotels.id"], name=op.f("fk_rooms_hotel_id")
        ),
        sa.ForeignKeyConstraint(
            ["room_type_id"],
            ["room_types.id"],
            name=op.f("fk_rooms_room_type_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rooms")),
        sa.UniqueConstraint(
            "hotel_id", "number", name=op.f("uq_rooms_hotel_id_number")
        ),
    )
    op.create_index(
        "ix_rooms_available",
        "rooms",
        ["hotel_id", "room_type_id", "price_per_night"],
        unique=False,
        postgresql_where=sa.text("is_active"),
    )
    op.create_index(
        op.f("ix_rooms_room_type_id"), "rooms", ["room_type_id"], unique=False
    )
    op.create_table(
        "sessions",
        sa.Column(
            "id", sa.BigInteger(), sa.Identity(always=False), nullable=False
        ),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_sessions_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sessions_token_hash")),
    )
    op.create_index(
        op.f("ix_sessions_user_id"), "sessions", ["user_id"], unique=False
    )
    op.create_table(
        "bookings",
        sa.Column(
            "id", sa.BigInteger(), sa.Identity(always=False), nullable=False
        ),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("room_id", sa.BigInteger(), nullable=False),
        sa.Column("check_in", sa.Date(), nullable=False),
        sa.Column("check_out", sa.Date(), nullable=False),
        sa.Column(
            "price_per_night",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "confirmed",
                "rejected",
                "expired",
                "cancelled",
                name="ck_bookings_status",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_by", sa.BigInteger(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "price_per_night > 0 AND price_per_night <> 'NaN'",
            name="ck_bookings_price",
        ),
        sa.CheckConstraint(
            "status = 'cancelled' OR "
            "(status IN ('confirmed', 'rejected')) = (decided_by IS NOT NULL)",
            name="ck_bookings_decision_status",
        ),
        sa.CheckConstraint(
            "(decided_by IS NULL) = (decided_at IS NULL)",
            name="ck_bookings_decision_pair",
        ),
        sa.CheckConstraint("check_in < check_out", name="ck_bookings_dates"),
        sa.CheckConstraint(
            "created_at < expires_at", name="ck_bookings_expiry"
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["users.id"], name=op.f("fk_bookings_decided_by")
        ),
        sa.ForeignKeyConstraint(
            ["room_id"], ["rooms.id"], name=op.f("fk_bookings_room_id")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_bookings_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bookings")),
    )
    op.create_index(
        "ix_bookings_pending",
        "bookings",
        ["expires_at"],
        unique=False,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        op.f("ix_bookings_room_id"), "bookings", ["room_id"], unique=False
    )
    op.create_index(
        op.f("ix_bookings_user_id_created_at"),
        "bookings",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "room_views",
        sa.Column(
            "id", sa.BigInteger(), sa.Identity(always=False), nullable=False
        ),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("room_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "viewed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["room_id"], ["rooms.id"], name=op.f("fk_room_views_room_id")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_room_views_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_room_views")),
    )
    op.create_index(
        op.f("ix_room_views_room_id_viewed_at"),
        "room_views",
        ["room_id", "viewed_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_room_views_user_id_viewed_at"),
        "room_views",
        ["user_id", "viewed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("room_views")
    op.drop_table("bookings")
    op.drop_table("sessions")
    op.drop_table("rooms")
    op.drop_table("hotel_managers")
    op.drop_table("users")
    op.drop_table("room_types")
    op.drop_table("hotels")
