import uuid
from datetime import datetime

import numpy as np
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    PrimaryKeyConstraint,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ROLES = ("citizen", "officer", "admin")
STATUSES = ("submitted", "in_progress", "resolved", "closed", "rejected")
OPEN_STATUSES = ("submitted", "in_progress")
SENSOR_KINDS = ("bin", "drain", "light", "air")
PRIORITIES = ("low", "medium", "high", "critical")


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DateTime(timezone=True)}


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def fk(target: str, *, ondelete: str = "CASCADE", **kwargs) -> Mapped:
    return mapped_column(ForeignKey(target, ondelete=ondelete), **kwargs)


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("severity BETWEEN 1 AND 5", name="severity"),
        CheckConstraint("sla_hours > 0", name="sla_hours"),
    )

    key: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    severity: Mapped[int]
    sla_hours: Mapped[int]
    department_id: Mapped[int] = fk("departments.id", ondelete="RESTRICT")

    department: Mapped[Department] = relationship(lazy="joined")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        one_of("role", ROLES),
        one_of("theme", ("system", "light", "dark")),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=ROLES[0])
    # Only set for officers: they work on the complaints of one department.
    department_id: Mapped[int | None] = fk("departments.id", ondelete="SET NULL")
    is_active: Mapped[bool] = mapped_column(default=True)
    theme: Mapped[str] = mapped_column(String(10), default="system")
    notifications_enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = created()
    last_login_at: Mapped[datetime | None]


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()

    user: Mapped[User] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", text("created_at DESC")),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(500))
    link: Mapped[str | None] = mapped_column(String(300))
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_created", text("created_at DESC")),)

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")
    action: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(200))
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = created()

    actor: Mapped[User | None] = relationship()


class Complaint(Base):
    __tablename__ = "complaints"
    __table_args__ = (
        one_of("status", STATUSES),
        one_of("priority", PRIORITIES),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
        Index("ix_complaints_status_due", "status", "due_at"),
        Index("ix_complaints_category_created", "category_key", "created_at"),
        Index("ix_complaints_created", text("created_at DESC")),
        # Used to find complaints near a point (duplicate check and map).
        Index("ix_complaints_location", "latitude", "longitude"),
        # Finds texts with a similar meaning without comparing all rows (HNSW).
        Index(
            "ix_complaints_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),  # fmt: skip
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(2000))
    # The meaning of title and description as 384 numbers, see app/ml/sentences.py. Loaded only when it is needed.
    embedding: Mapped[np.ndarray | None] = mapped_column(Vector(384), deferred=True)
    category_key: Mapped[str] = fk("categories.key", ondelete="RESTRICT")
    status: Mapped[str] = mapped_column(String(12), default="submitted")
    priority: Mapped[str] = mapped_column(String(10))
    priority_score: Mapped[int]
    latitude: Mapped[float]
    longitude: Mapped[float]
    address: Mapped[str] = mapped_column(String(200))
    borough: Mapped[str] = mapped_column(String(20))
    reporter_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", index=True)
    assignee_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL", index=True)
    # The sensor that found or confirmed the problem
    sensor_id: Mapped[int | None] = fk("sensors.id", ondelete="SET NULL", index=True)
    # What the model said when the complaint was created, kept to measure it later.
    suggested_category: Mapped[str | None] = mapped_column(String(20))
    solved_in_7_days_probability: Mapped[float | None]
    supporters: Mapped[int] = mapped_column(default=0)
    rating: Mapped[int | None]
    escalated: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = created()
    due_at: Mapped[datetime]
    resolved_at: Mapped[datetime | None]

    category: Mapped[Category] = relationship(lazy="joined")
    reporter: Mapped[User | None] = relationship(foreign_keys=[reporter_id])
    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_id], lazy="joined")
    sensor: Mapped["Sensor | None"] = relationship()
    updates: Mapped[list["ComplaintUpdate"]] = relationship(order_by="ComplaintUpdate.created_at")
    photo: Mapped["Photo | None"] = relationship()


class Sensor(Base):
    """A device in the city that sends one number again and again, for example how full a bin is."""

    __tablename__ = "sensors"
    __table_args__ = (one_of("kind", SENSOR_KINDS),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(10))
    address: Mapped[str] = mapped_column(String(200))
    borough: Mapped[str] = mapped_column(String(20))
    latitude: Mapped[float]
    longitude: Mapped[float]
    is_simulated: Mapped[bool] = mapped_column(default=False)
    key_version: Mapped[int] = mapped_column(default=1)
    last_number: Mapped[int] = mapped_column(BigInteger, default=0)
    last_value: Mapped[float | None]
    battery: Mapped[int | None]
    last_seen_at: Mapped[datetime | None] = mapped_column(index=True)
    bad_readings: Mapped[int] = mapped_column(default=0)
    good_readings: Mapped[int] = mapped_column(default=0)
    has_problem: Mapped[bool] = mapped_column(default=False)
    is_offline: Mapped[bool] = mapped_column(default=False)


class Reading(Base):
    __tablename__ = "readings"
    __table_args__ = (Index("ix_readings_sensor_created", "sensor_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sensor_id: Mapped[int] = fk("sensors.id")
    value: Mapped[float]
    created_at: Mapped[datetime] = created()


class ComplaintUpdate(Base):
    """One line of the timeline: a status change, a comment, or both."""

    __tablename__ = "complaint_updates"

    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = fk("complaints.id", index=True)
    author_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")
    status: Mapped[str | None] = mapped_column(String(12))
    message: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = created()

    author: Mapped[User | None] = relationship(lazy="joined")


class Photo(Base):
    __tablename__ = "photos"

    complaint_id: Mapped[int] = fk("complaints.id", primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)


class Support(Base):
    """A citizen who has the same problem. One row per person and complaint."""

    __tablename__ = "supports"
    __table_args__ = (PrimaryKeyConstraint("complaint_id", "user_id"),)

    complaint_id: Mapped[int] = fk("complaints.id")
    user_id: Mapped[uuid.UUID] = fk("users.id")
