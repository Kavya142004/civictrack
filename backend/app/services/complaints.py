import io
from datetime import UTC, datetime, timedelta

from PIL import Image, UnidentifiedImageError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError, Conflict, Forbidden, NotFound
from app.db.models import (
    OPEN_STATUSES,
    Category,
    Complaint,
    ComplaintUpdate,
    Photo,
    Support,
    User,
)
from app.ml.sentences import embed
from app.services.audit import add_audit_log
from app.services.geo import find_borough
from app.services.intelligence import calculate_priority, solved_in_7_days, suggest_categories
from app.services.notifications import notify

# Which status can follow which. Everything else is refused.
NEXT_STATUS = {
    "submitted": {"in_progress", "rejected"},
    "in_progress": {"resolved", "rejected"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
    "rejected": set(),
}


def reference(complaint: Complaint) -> str:
    return f"CT-{complaint.id:05d}"


def get_complaint(db: Session, complaint_id: int) -> Complaint:
    complaint = db.get(Complaint, complaint_id)
    if complaint is None:
        raise NotFound("Complaint not found.")
    return complaint


def can_manage(user: User, complaint: Complaint) -> bool:
    same_department = user.department_id == complaint.category.department_id
    return user.role == "admin" or (user.role == "officer" and same_department)


def check_location(latitude: float, longitude: float) -> str:
    borough = find_borough(latitude, longitude)
    if borough is None:
        raise AppError("This location is outside the city. Move the pin and try again.")
    return borough


def create_complaint(db: Session, user: User | None, data: dict) -> Complaint:
    """``user`` is None when a sensor found the problem."""
    category = db.get(Category, data["category_key"])
    if category is None:
        raise AppError("Unknown category.")
    borough = check_location(data["latitude"], data["longitude"])
    now = datetime.now(UTC)
    text = f"{data['title']} {data['description']}"
    score, priority = calculate_priority(category.severity, text, 0)
    meaning = embed([text])[0]
    complaint = Complaint(
        **data,
        embedding=meaning,
        borough=borough,
        reporter_id=user and user.id,
        priority=priority,
        priority_score=score,
        suggested_category=suggest_categories(meaning, 1)[0]["key"],
        solved_in_7_days_probability=solved_in_7_days(category.key, borough, now),
        created_at=now,
        due_at=now + timedelta(hours=category.sla_hours),
    )
    complaint.updates.append(ComplaintUpdate(author_id=user and user.id, status="submitted"))
    db.add(complaint)
    db.flush()
    officers = select(User).where(
        User.role == "officer", User.department_id == category.department_id
    )
    for officer in db.scalars(officers):
        notify(
            db, officer, f"New {priority} priority complaint", complaint.title,
            f"/app/complaints/{complaint.id}",
        )  # fmt: skip
    db.commit()
    return complaint


def update_complaint(
    db: Session, user: User, complaint: Complaint, status: str | None, category_key: str | None,
    message: str,
) -> None:  # fmt: skip
    if not can_manage(user, complaint):
        raise Forbidden("Only the responsible department can update this complaint.")
    if status == complaint.status:
        status = None
    if status:
        if status not in NEXT_STATUS[complaint.status]:
            raise AppError(f"A {complaint.status} complaint cannot become {status}.")
        if status == "rejected" and not message:
            raise AppError("Explain why the complaint is rejected.")
        complaint.status = status
        if status == "in_progress":
            complaint.assignee_id = user.id
            complaint.resolved_at = None
        if status == "resolved":
            complaint.resolved_at = datetime.now(UTC)
    if category_key and category_key != complaint.category_key:
        change_category(db, complaint, category_key)
        message = message or f"Moved to {complaint.category.name}."
    if not status and not message:
        raise AppError("Nothing to update.")
    db.add(
        ComplaintUpdate(
            complaint_id=complaint.id, author_id=user.id, status=status, message=message
        )
    )
    add_audit_log(
        db, user, "complaint.updated", reference(complaint),
        status=complaint.status, category=complaint.category_key,
    )  # fmt: skip
    title = f"{reference(complaint)} is {complaint.status.replace('_', ' ')}"
    notify(db, complaint.reporter, title, message or complaint.title,
           f"/app/complaints/{complaint.id}")  # fmt: skip
    db.commit()


def change_category(db: Session, complaint: Complaint, category_key: str) -> None:
    category = db.get(Category, category_key)
    if category is None:
        raise AppError("Unknown category.")
    complaint.category = category
    complaint.due_at = complaint.created_at + timedelta(hours=category.sla_hours)
    complaint.assignee_id = None
    set_priority(complaint)


def set_priority(complaint: Complaint) -> None:
    complaint.priority_score, complaint.priority = calculate_priority(
        complaint.category.severity,
        f"{complaint.title} {complaint.description}",
        complaint.supporters,
    )


def add_support(db: Session, user: User, complaint: Complaint) -> None:
    # Lock the row, so two people supporting at the same moment are both counted.
    db.refresh(complaint, with_for_update={"of": Complaint})
    if complaint.status not in OPEN_STATUSES:
        raise AppError("Only open complaints can be supported.")
    if complaint.reporter_id == user.id:
        raise AppError("You reported this complaint yourself.")
    if db.get(Support, (complaint.id, user.id)):
        raise Conflict("You already support this complaint.")
    db.add(Support(complaint_id=complaint.id, user_id=user.id))
    complaint.supporters += 1
    set_priority(complaint)
    db.commit()


def review_result(
    db: Session, user: User, complaint: Complaint, rating: int, solved: bool, message: str
) -> None:
    """The reporter confirms that the problem is solved, or opens the complaint again."""
    if complaint.reporter_id != user.id:
        raise Forbidden("Only the reporter can review the result.")
    if complaint.status != "resolved":
        raise AppError("The complaint is not marked as resolved.")
    complaint.rating = rating
    complaint.status = "closed" if solved else "in_progress"
    if not solved:
        complaint.resolved_at = None
        notify(db, complaint.assignee, f"{reference(complaint)} was reopened",
               message or complaint.title, f"/app/complaints/{complaint.id}")  # fmt: skip
    db.add(
        ComplaintUpdate(
            complaint_id=complaint.id, author_id=user.id, status=complaint.status, message=message
        )
    )
    db.commit()


def save_photo(db: Session, user: User, complaint: Complaint, content: bytes) -> None:
    if complaint.reporter_id != user.id:
        raise Forbidden("Only the reporter can add a photo.")
    try:
        image = Image.open(io.BytesIO(content), formats=["JPEG", "PNG", "WEBP"])
        image.thumbnail((1280, 1280))
        # Saving again as JPEG removes hidden data, such as the GPS position of the phone.
        output = io.BytesIO()
        image.convert("RGB").save(output, "JPEG", quality=82)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise AppError("Upload a JPEG, PNG or WebP image.") from error
    db.merge(Photo(complaint_id=complaint.id, content=output.getvalue()))
    db.commit()


def escalate_overdue(db: Session) -> int:
    """Mark complaints that passed their deadline and tell the responsible officers.

    UPDATE ... RETURNING gives each complaint to only one server, so nobody is
    notified twice when several copies of the application are running.
    """
    ids = db.scalars(
        update(Complaint)
        .where(
            Complaint.status.in_(OPEN_STATUSES),
            Complaint.due_at < datetime.now(UTC),
            Complaint.escalated.is_(False),
        )
        .values(escalated=True)
        .returning(Complaint.id)
    ).all()
    overdue = db.scalars(select(Complaint).where(Complaint.id.in_(ids))).all()
    for officer in db.scalars(select(User).where(User.role == "officer")):
        mine = [c for c in overdue if c.category.department_id == officer.department_id]
        if mine:
            notify(db, officer, f"{len(mine)} complaint(s) passed the deadline",
                   mine[0].title, "/app/complaints?overdue=true")  # fmt: skip
    db.commit()
    return len(ids)
