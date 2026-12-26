import csv
import io
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import Select, or_, select

from app.api.deps import CurrentUser, Db, PageParams, paginate, require_role, search_pattern
from app.api.schemas import ActorOut, ApiModel, Page
from app.core.cache import check_rate_limit
from app.core.errors import AppError, NotFound
from app.db.models import OPEN_STATUSES, STATUSES, Complaint, ComplaintUpdate, Photo, Support, User
from app.ml.sentences import embed
from app.services import complaints as service
from app.services.intelligence import (
    find_duplicates,
    find_solved_before,
    solved_in_7_days,
    suggest_categories,
)

router = APIRouter(prefix="/complaints", tags=["Complaints"])
StaffUser = Annotated[User, Depends(require_role("officer", "admin"))]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
MAX_PHOTO_BYTES = 5 * 1024 * 1024


def text_field(minimum: int, maximum: int):
    return StringConstraints(strip_whitespace=True, min_length=minimum, max_length=maximum)


class ComplaintIn(BaseModel):
    title: Annotated[str, text_field(5, 120)]
    description: Annotated[str, text_field(10, 2000)]
    category_key: Annotated[str, Field(max_length=20)]
    address: Annotated[str, text_field(3, 200)]
    latitude: Latitude
    longitude: Longitude


class SuggestIn(BaseModel):
    text: Annotated[str, text_field(10, 2200)]
    category_key: str | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None


class UpdateIn(BaseModel):
    status: Literal["in_progress", "resolved", "rejected"] | None = None
    category_key: str | None = None
    message: Annotated[str, text_field(0, 1000)] = ""


class CommentIn(BaseModel):
    message: Annotated[str, text_field(1, 1000)]


class ReviewIn(BaseModel):
    solved: bool
    rating: Annotated[int, Field(ge=1, le=5)]
    message: Annotated[str, text_field(0, 1000)] = ""


class CategoryName(ApiModel):
    key: str
    name: str


class ComplaintRow(ApiModel):
    id: int
    title: str
    category: CategoryName
    status: str
    priority: str
    priority_score: int
    address: str
    borough: str
    supporters: int
    created_at: datetime
    due_at: datetime
    resolved_at: datetime | None
    assignee: ActorOut | None


class TimelineOut(ApiModel):
    id: int
    status: str | None
    message: str
    created_at: datetime
    author: ActorOut | None


class SensorName(ApiModel):
    id: int
    name: str


class ComplaintOut(ComplaintRow):
    description: str
    latitude: float
    longitude: float
    department: str
    solved_in_7_days_probability: float | None
    rating: int | None
    updates: list[TimelineOut]
    reporter_name: str | None
    has_photo: bool
    sensor: SensorName | None
    is_mine: bool
    can_manage: bool
    supported_by_me: bool
    next_statuses: list[str]


def filter_complaints(
    user: CurrentUser,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Literal[STATUSES] | None = None,
    category: str | None = None,
    borough: str | None = None,
    priority: str | None = None,
    mine: bool = False,
    department: bool = False,
    overdue: bool = False,
) -> Select:
    """Shared by the table and the CSV export, so both always show the same rows."""
    query = select(Complaint)
    if q:
        number = q.upper().removeprefix("CT-")
        if number.isdigit() and len(number) < 10:
            query = query.where(Complaint.id == int(number))
        else:
            pattern = search_pattern(q)
            query = query.where(
                or_(Complaint.title.ilike(pattern), Complaint.address.ilike(pattern))
            )
    if status:
        query = query.where(Complaint.status == status)
    if category:
        query = query.where(Complaint.category_key == category)
    if borough:
        query = query.where(Complaint.borough == borough)
    if priority:
        query = query.where(Complaint.priority == priority)
    if mine:
        query = query.where(Complaint.reporter_id == user.id)
    if department and user.department_id:
        query = query.where(Complaint.category.has(department_id=user.department_id))
    if overdue:
        query = query.where(
            Complaint.status.in_(OPEN_STATUSES), Complaint.due_at < datetime.now(UTC)
        )
    return query


FilteredQuery = Annotated[Select, Depends(filter_complaints)]


@router.get("", response_model=Page[ComplaintRow])
def list_complaints(
    db: Db,
    query: FilteredQuery,
    paging: PageParams,
    sort: Literal["newest", "priority", "deadline"] = "newest",
):
    order = {
        "newest": Complaint.created_at.desc(),
        "priority": Complaint.priority_score.desc(),
        "deadline": Complaint.due_at.asc(),
    }[sort]
    return paginate(db, query.order_by(order, Complaint.id.desc()), paging)


def safe_cell(value: object) -> str:
    """Excel runs cells that start with = + - or @ as formulas. A quote stops that."""
    text = str(value if value is not None else "")
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


@router.get("/export.csv")
def export_csv(_: StaffUser, db: Db, query: FilteredQuery):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Reference", "Title", "Category", "Status", "Priority", "Address", "Borough",
                     "Created", "Due", "Resolved"])  # fmt: skip
    for c in db.scalars(query.order_by(Complaint.created_at.desc()).limit(10_000)):
        row = [service.reference(c), c.title, c.category.name, c.status, c.priority, c.address,
               c.borough, c.created_at.isoformat(), c.due_at.isoformat(),
               c.resolved_at.isoformat() if c.resolved_at else ""]  # fmt: skip
        writer.writerow([safe_cell(value) for value in row])
    return Response(output.getvalue(), media_type="text/csv")


@router.post("/suggest")
def suggest(body: SuggestIn, user: CurrentUser, db: Db):
    """Called while the citizen fills in the form: category, time estimate and duplicates."""
    check_rate_limit(f"suggest:{user.id}", 60, 60)
    meaning = embed([body.text])[0]
    categories = suggest_categories(meaning)
    category = body.category_key or categories[0]["key"]
    result = {"categories": categories, "solved_in_7_days": None, "duplicates": []}
    if body.latitude is not None and body.longitude is not None:
        borough = service.check_location(body.latitude, body.longitude)
        result["solved_in_7_days"] = solved_in_7_days(category, borough, datetime.now(UTC))
        duplicates = find_duplicates(db, meaning, body.latitude, body.longitude)
        result["duplicates"] = [ComplaintRow.model_validate(c) for c in duplicates]
    return result


@router.post("", response_model=ComplaintRow, status_code=201)
def create(body: ComplaintIn, user: CurrentUser, db: Db):
    check_rate_limit(f"create:{user.id}", 20, 3600)
    return service.create_complaint(db, user, body.model_dump())


def describe(db: Db, user: User, complaint: Complaint) -> ComplaintOut:
    is_mine = complaint.reporter_id == user.id
    can_manage = service.can_manage(user, complaint)
    reporter = complaint.reporter
    # Other citizens can read the complaint but not who reported it.
    show_name = reporter is not None and (is_mine or user.role != "citizen")
    allowed = service.NEXT_STATUS[complaint.status] - {"closed"} if can_manage else set()
    data = ComplaintRow.model_validate(complaint).model_dump()
    return ComplaintOut(
        **data,
        description=complaint.description,
        latitude=complaint.latitude,
        longitude=complaint.longitude,
        department=complaint.category.department.name,
        solved_in_7_days_probability=complaint.solved_in_7_days_probability,
        rating=complaint.rating,
        updates=[TimelineOut.model_validate(u) for u in complaint.updates],
        reporter_name=reporter.full_name if show_name else None,
        has_photo=db.scalar(select(Photo.complaint_id).filter_by(complaint_id=complaint.id))
        is not None,
        sensor=complaint.sensor,
        is_mine=is_mine,
        can_manage=can_manage,
        supported_by_me=db.get(Support, (complaint.id, user.id)) is not None,
        next_statuses=sorted(allowed),
    )


@router.get("/{complaint_id}", response_model=ComplaintOut)
def read(complaint_id: int, user: CurrentUser, db: Db):
    return describe(db, user, service.get_complaint(db, complaint_id))


class SolvedBefore(ComplaintRow):
    solution: str


@router.get("/{complaint_id}/solved-before", response_model=list[SolvedBefore])
def solved_before(complaint_id: int, _: StaffUser, db: Db):
    """For the officer: what did we do the last time?"""
    complaint = service.get_complaint(db, complaint_id)
    if complaint.embedding is None:
        return []
    return [
        SolvedBefore(
            **ComplaintRow.model_validate(c).model_dump(),
            solution=[u.message for u in c.updates if u.status == "resolved" and u.message][-1],
        )
        for c in find_solved_before(db, complaint)
    ]


@router.patch("/{complaint_id}", response_model=ComplaintOut)
def update(complaint_id: int, body: UpdateIn, user: StaffUser, db: Db):
    complaint = service.get_complaint(db, complaint_id)
    service.update_complaint(db, user, complaint, body.status, body.category_key, body.message)
    db.expire_all()
    return describe(db, user, complaint)


@router.post("/{complaint_id}/comments", response_model=TimelineOut, status_code=201)
def comment(complaint_id: int, body: CommentIn, user: CurrentUser, db: Db):
    complaint = service.get_complaint(db, complaint_id)
    update = ComplaintUpdate(complaint_id=complaint.id, author_id=user.id, message=body.message)
    db.add(update)
    db.commit()
    return update


@router.post("/{complaint_id}/support", status_code=204)
def support(complaint_id: int, user: CurrentUser, db: Db) -> None:
    service.add_support(db, user, service.get_complaint(db, complaint_id))


@router.post("/{complaint_id}/review", status_code=204)
def review(complaint_id: int, body: ReviewIn, user: CurrentUser, db: Db) -> None:
    complaint = service.get_complaint(db, complaint_id)
    service.review_result(db, user, complaint, body.rating, body.solved, body.message)


@router.put("/{complaint_id}/photo", status_code=204)
def upload_photo(
    complaint_id: int, user: CurrentUser, db: Db, photo: Annotated[UploadFile, File()]
) -> None:
    content = photo.file.read(MAX_PHOTO_BYTES + 1)
    if len(content) > MAX_PHOTO_BYTES:
        raise AppError("The photo must be smaller than 5 MB.")
    service.save_photo(db, user, service.get_complaint(db, complaint_id), content)


@router.get("/{complaint_id}/photo")
def read_photo(complaint_id: int, _: CurrentUser, db: Db):
    photo = db.get(Photo, complaint_id)
    if photo is None:
        raise NotFound("This complaint has no photo.")
    return Response(photo.content, media_type="image/jpeg")
