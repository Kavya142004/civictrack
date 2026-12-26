"""Dashboard numbers, map data, category settings and model quality."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import Date, cast, func, select

from app.api.deps import AdminUser, CurrentUser, Db
from app.api.schemas import ApiModel
from app.core.cache import get_cache
from app.core.errors import NotFound
from app.db.models import OPEN_STATUSES, Category, Complaint, Department
from app.services.audit import add_audit_log
from app.services.intelligence import find_hotspots, load_metrics

router = APIRouter(tags=["Insights"])
Days = Annotated[int, Query(ge=1, le=365)]


def to_hours(value) -> float | None:
    """PostgreSQL returns a Decimal, which cannot be saved as JSON."""
    return None if value is None else round(float(value), 1)


@router.get("/stats")
def stats(user: CurrentUser, db: Db, days: Days = 30):
    """Officers see their department, everyone else sees the whole city."""
    department_id = user.department_id if user.role == "officer" else None
    key = f"stats:{department_id}:{days}"
    cached = get_cache().get(key)
    if cached:
        return cached

    now = datetime.now(UTC)
    since = now - timedelta(days=days)
    keys = select(Category.key)
    if department_id:
        keys = keys.where(Category.department_id == department_id)
    scope = Complaint.category_key.in_(keys)
    recent = [scope, Complaint.created_at >= since]
    is_open = Complaint.status.in_(OPEN_STATUSES)
    hours = func.extract("epoch", Complaint.resolved_at - Complaint.created_at) / 3600

    totals = db.execute(
        select(
            func.count().label("total"),
            func.count().filter(is_open).label("open"),
            func.count().filter(is_open, Complaint.due_at < now).label("overdue"),
            func.count(Complaint.resolved_at).label("resolved"),
            func.count().filter(Complaint.resolved_at <= Complaint.due_at).label("on_time"),
            func.percentile_cont(0.5).within_group(hours).label("median_hours"),
            func.avg(Complaint.rating).label("rating"),
        ).where(*recent)
    ).one()

    def counts(column):
        rows = db.execute(select(column, func.count()).where(*recent).group_by(column)).all()
        return {name: count for name, count in rows}

    by_category = db.execute(
        select(
            Category.name,
            func.count().label("total"),
            func.count().filter(is_open).label("open"),
            func.percentile_cont(0.5).within_group(hours).label("median_hours"),
        )
        .join(Category)
        .where(*recent)
        .group_by(Category.name)
        .order_by(func.count().desc())
    ).all()

    created_day = cast(Complaint.created_at, Date)
    resolved_day = cast(Complaint.resolved_at, Date)
    created_counts = dict(
        db.execute(select(created_day, func.count()).where(*recent).group_by(created_day)).all()
    )
    resolved_counts = dict(
        db.execute(
            select(resolved_day, func.count())
            .where(scope, Complaint.resolved_at >= since)
            .group_by(resolved_day)
        ).all()
    )
    dates = [(since + timedelta(days=i)).date() for i in range(days + 1)]
    result = {
        "total": totals.total,
        "open": totals.open,
        "overdue": totals.overdue,
        "resolved": totals.resolved,
        "on_time_rate": round(totals.on_time / totals.resolved, 3) if totals.resolved else None,
        "median_hours": to_hours(totals.median_hours),
        "average_rating": round(float(totals.rating), 1) if totals.rating else None,
        "by_status": counts(Complaint.status),
        "by_priority": counts(Complaint.priority),
        "by_borough": counts(Complaint.borough),
        "by_category": [
            {
                "name": row.name,
                "total": row.total,
                "open": row.open,
                "median_hours": to_hours(row.median_hours),
            }
            for row in by_category
        ],
        "per_day": [
            {
                "date": date.isoformat(),
                "created": created_counts.get(date, 0),
                "resolved": resolved_counts.get(date, 0),
            }
            for date in dates
        ],
    }
    get_cache().set(key, result, 60)
    return result


@router.get("/map")
def map_data(_: CurrentUser, db: Db, days: Days = 14, category: str | None = None):
    since = datetime.now(UTC) - timedelta(days=days)
    query = (
        select(Complaint)
        .where(Complaint.created_at >= since)
        .order_by(Complaint.created_at.desc())
        .limit(2000)
    )
    if category:
        query = query.where(Complaint.category_key == category)
    points = [
        {
            "id": c.id,
            "title": c.title,
            "category": c.category.name,
            "status": c.status,
            "priority": c.priority,
            "latitude": c.latitude,
            "longitude": c.longitude,
        }
        for c in db.scalars(query)
    ]
    return {"points": points, "hotspots": find_hotspots(db, days, category)}


class DepartmentOut(ApiModel):
    id: int
    name: str


class CategoryOut(ApiModel):
    key: str
    name: str
    severity: int
    sla_hours: int
    department: DepartmentOut


class CategoryIn(BaseModel):
    severity: Annotated[int, Field(ge=1, le=5)]
    sla_hours: Annotated[int, Field(ge=1, le=2000)]


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(_: CurrentUser, db: Db):
    return db.scalars(select(Category).order_by(Category.name)).all()


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(_: CurrentUser, db: Db):
    return db.scalars(select(Department).order_by(Department.name)).all()


@router.patch("/categories/{key}", response_model=CategoryOut)
def update_category(key: str, body: CategoryIn, admin: AdminUser, db: Db):
    """The new values are used for complaints created from now on."""
    category = db.get(Category, key)
    if category is None:
        raise NotFound("Category not found.")
    category.severity, category.sla_hours = body.severity, body.sla_hours
    add_audit_log(db, admin, "category.updated", category.name, **body.model_dump())
    db.commit()
    return category


@router.get("/model-metrics")
def model_metrics(_: CurrentUser):
    return load_metrics()
