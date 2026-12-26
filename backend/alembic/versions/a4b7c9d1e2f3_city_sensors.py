"""City sensors and their readings"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a4b7c9d1e2f3"
down_revision: str | None = "8c1d2e7f4a90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sensors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("address", sa.String(200), nullable=False),
        sa.Column("borough", sa.String(20), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), nullable=False),
        sa.Column("key_version", sa.Integer(), nullable=False),
        sa.Column("last_number", sa.BigInteger(), nullable=False),
        sa.Column("last_value", sa.Float()),
        sa.Column("battery", sa.Integer()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        sa.Column("bad_readings", sa.Integer(), nullable=False),
        sa.Column("good_readings", sa.Integer(), nullable=False),
        sa.Column("has_problem", sa.Boolean(), nullable=False),
        sa.Column("is_offline", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('bin', 'drain', 'light', 'air')", name=op.f("ck_sensors_kind")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sensors")),
    )
    op.create_index(op.f("ix_sensors_last_seen_at"), "sensors", ["last_seen_at"])
    op.create_table(
        "readings",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("sensor_id", sa.Integer(), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["sensor_id"],
            ["sensors.id"],
            name=op.f("fk_readings_sensor_id_sensors"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_readings")),
    )
    op.create_index("ix_readings_sensor_created", "readings", ["sensor_id", "created_at"])
    op.add_column("complaints", sa.Column("sensor_id", sa.Integer()))
    op.create_foreign_key(
        op.f("fk_complaints_sensor_id_sensors"),
        "complaints",
        "sensors",
        ["sensor_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_complaints_sensor_id"), "complaints", ["sensor_id"])


def downgrade() -> None:
    op.drop_column("complaints", "sensor_id")
    op.drop_table("readings")
    op.drop_table("sensors")
