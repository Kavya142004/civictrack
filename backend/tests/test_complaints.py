import io
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image
from sqlalchemy import select

from app.db.models import Category, Complaint, Department, Notification
from app.main import app  # noqa: F401
from app.ml.sentences import embed
from app.seed import add_categories
from app.services.complaints import escalate_overdue
from app.services.geo import distance_m, find_borough
from app.services.intelligence import (
    calculate_priority,
    find_hotspots,
    solved_in_7_days,
    suggest_categories,
)

MANHATTAN = {"latitude": 40.7580, "longitude": -73.9855}
BODY = {
    "title": "Deep pothole near the bus stop",
    "description": "Two bikes have already hit this pothole on the main road.",
    "category_key": "roads",
    "address": "Broadway and 45th Street",
    **MANHATTAN,
}


@pytest.fixture(autouse=True)
def categories(db):
    add_categories(db)
    db.commit()


@pytest.fixture
def officer(make_account, db):
    department = db.scalar(select(Department).where(Department.name == "Transport"))
    return make_account("officer@example.com", role="officer", department_id=department.id)


def report(account, **changes) -> dict:
    response = account.post("/complaints", json=BODY | changes)
    assert response.status_code == 201, response.text
    return response.json()


# --- helper functions ---


def test_distance_and_borough():
    assert distance_m(40.0, -74.0, 40.0, -74.0) == 0
    assert distance_m(40.0, -74.0, 41.0, -74.0) == pytest.approx(111_195, rel=0.001)
    assert find_borough(40.7580, -73.9855) == "Manhattan"
    assert find_borough(40.6782, -73.9442) == "Brooklyn"
    assert find_borough(28.61, 77.20) is None


@pytest.mark.parametrize(
    ("severity", "text", "supporters", "expected"),
    [
        (1, "loud music", 0, (12, "low")),
        (3, "pothole", 0, (36, "medium")),
        (3, "pothole near school", 0, (56, "high")),
        (5, "wires sparking near children", 50, (100, "critical")),
    ],
)
def test_priority_rules(severity, text, supporters, expected):
    assert calculate_priority(severity, text, supporters) == expected


def test_model_suggests_sensible_categories():
    assert (
        suggest_categories(embed(["the traffic light at the crossing is broken"])[0])[0]["key"]
        == "traffic"
    )
    assert suggest_categories(embed(["rats are running in the kitchen"])[0])[0]["key"] == "health"
    top = suggest_categories(embed(["water pipe is leaking"])[0])
    assert len(top) == 3 and top[0]["probability"] >= top[1]["probability"]
    assert len(suggest_categories(embed(["zzzz qqqq"])[0])) == 3  # unknown words must not crash


def test_resolution_model_knows_slow_and_fast_categories():
    monday = datetime(2026, 1, 5, 10, tzinfo=UTC)
    assert solved_in_7_days("parking", "Queens", monday) > 0.9
    assert solved_in_7_days("housing", "Bronx", monday) < 0.6


# --- API ---


def test_citizen_reports_a_problem(user, officer):
    created = report(user)
    assert (created["status"], created["borough"]) == ("submitted", "Manhattan")
    detail = user.get(f"/complaints/{created['id']}").json()
    assert detail["department"] == "Transport" and detail["is_mine"]
    assert 0 <= detail["solved_in_7_days_probability"] <= 1
    assert officer.get("/notifications").json()["unread"] == 1


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"title": "abc"}, 422),
        ({"latitude": 200}, 422),
        ({"latitude": 28.61, "longitude": 77.20}, 400),
        ({"category_key": "aliens"}, 400),
    ],
)
def test_invalid_reports_are_refused(user, change, status):
    assert user.post("/complaints", json=BODY | change).status_code == status


def test_suggestion_finds_nearby_duplicate(user):
    first = report(user)
    text = "Big pothole on the road next to the bus stop"
    near = {"text": text, "category_key": "roads", "latitude": 40.7583, "longitude": -73.9850}
    result = user.post("/complaints/suggest", json=near).json()
    assert [d["id"] for d in result["duplicates"]] == [first["id"]]
    far = near | {"latitude": 40.70, "longitude": -73.99}
    assert user.post("/complaints/suggest", json=far).json()["duplicates"] == []


def test_duplicate_in_other_words_and_with_another_category(user):
    first = report(user)
    text = "The asphalt has a huge hole, my cycle got damaged close to the bus shelter"
    near = {"text": text, "category_key": "traffic", "latitude": 40.7583, "longitude": -73.9850}
    result = user.post("/complaints/suggest", json=near).json()
    assert [d["id"] for d in result["duplicates"]] == [first["id"]]
    other = near | {"text": "The bar plays loud music until four in the morning"}
    assert user.post("/complaints/suggest", json=other).json()["duplicates"] == []


def test_officer_sees_how_a_similar_problem_was_solved(user, officer):
    old = report(user)
    new = report(user, title="Hole in the asphalt", description="Bikes fall here.")
    path = f"/complaints/{new['id']}/solved-before"
    assert officer.get(path).json() == []
    officer.patch(f"/complaints/{old['id']}", json={"status": "in_progress"})
    done = {"status": "resolved", "message": "Filled with cold asphalt."}
    officer.patch(f"/complaints/{old['id']}", json=done)
    assert [c["solution"] for c in officer.get(path).json()] == ["Filled with cold asphalt."]
    assert user.get(path).status_code == 403


def test_full_life_of_a_complaint(user, officer):
    path = f"/complaints/{report(user)['id']}"
    started = officer.patch(path, json={"status": "in_progress", "message": "Team sent."})
    assert started.json()["assignee"]["id"] == officer.id
    assert officer.patch(path, json={"status": "resolved"}).status_code == 200
    # The citizen is not satisfied, so the complaint opens again.
    review = {"solved": False, "rating": 2, "message": "Still broken"}
    assert user.post(f"{path}/review", json=review).status_code == 204
    assert user.get(path).json()["status"] == "in_progress"
    officer.patch(path, json={"status": "resolved"})
    user.post(f"{path}/review", json={"solved": True, "rating": 5})
    final = user.get(path).json()
    assert (final["status"], final["rating"]) == ("closed", 5)
    assert [u["status"] for u in final["updates"]] == [
        "submitted", "in_progress", "resolved", "in_progress", "resolved", "closed",
    ]  # fmt: skip


def test_status_rules(user, officer):
    path = f"/complaints/{report(user)['id']}"
    assert officer.patch(path, json={"status": "resolved"}).status_code == 400  # not started
    assert officer.patch(path, json={"status": "rejected"}).status_code == 400  # needs a reason
    done = officer.patch(path, json={"status": "rejected", "message": "Not city property"})
    assert done.json()["next_statuses"] == []


def test_only_the_right_department_can_update(user, officer, make_account, db):
    parks = db.scalar(select(Department).where(Department.name == "Parks"))
    other = make_account("parks@example.com", role="officer", department_id=parks.id)
    path = f"/complaints/{report(user)['id']}"
    assert user.patch(path, json={"status": "in_progress"}).status_code == 403
    assert other.patch(path, json={"status": "in_progress"}).status_code == 403


def test_reporter_name_is_hidden_from_other_citizens(user, officer, make_account):
    path = f"/complaints/{report(user)['id']}"
    stranger = make_account("stranger@example.com")
    assert stranger.get(path).json()["reporter_name"] is None
    assert officer.get(path).json()["reporter_name"] == "Asha User"


def test_support_counts_once_per_person(user, make_account):
    path = f"/complaints/{report(user)['id']}"
    other = make_account("other@example.com")
    assert user.post(f"{path}/support").status_code == 400  # own complaint
    assert other.post(f"{path}/support").status_code == 204
    assert other.post(f"{path}/support").status_code == 409
    assert other.get(path).json()["supporters"] == 1


def test_photo_is_checked_and_cleaned(user, make_account):
    path = f"/complaints/{report(user)['id']}/photo"
    file = io.BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "secret location"
    Image.new("RGB", (2000, 1000), "red").save(file, "JPEG", exif=exif)
    assert user.put(path, files={"photo": ("a.jpg", file.getvalue())}).status_code == 204
    saved = Image.open(io.BytesIO(user.get(path).content))
    assert saved.size == (1280, 640) and not saved.getexif()
    assert user.put(path, files={"photo": ("a.jpg", b"<script>")}).status_code == 400
    stranger = make_account("stranger@example.com")
    assert stranger.put(path, files={"photo": ("a.jpg", file.getvalue())}).status_code == 403


def test_filters_and_csv_export(user, officer):
    report(user)
    report(user, title="=HYPERLINK attack title", category_key="noise")
    assert user.get("/complaints", params={"category": "noise"}).json()["total"] == 1
    assert user.get("/complaints", params={"q": "pothole"}).json()["total"] == 1
    assert user.get("/complaints", params={"q": "ct-1"}).json()["total"] == 1
    assert officer.get("/complaints", params={"department": True}).json()["total"] == 1
    assert user.get("/complaints/export.csv").status_code == 403
    assert "'=HYPERLINK" in officer.get("/complaints/export.csv").text


def test_overdue_complaints_are_escalated_once(user, officer, db):
    complaint = db.get(Complaint, report(user)["id"])
    complaint.due_at = datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    assert escalate_overdue(db) == 1
    assert escalate_overdue(db) == 0
    titles = db.scalars(select(Notification.title).where(Notification.user_id == officer.id)).all()
    assert "1 complaint(s) passed the deadline" in titles


def test_hotspots_need_enough_close_complaints(db):
    now = datetime.now(UTC)
    for i in range(8):
        # Seven complaints within a few metres and one far away.
        latitude = 40.75 + (0.1 if i == 7 else i * 0.0001)
        db.add(
            Complaint(title="Noise", description="x", category_key="noise", priority="low",
                      priority_score=12, latitude=latitude, longitude=-73.98, address="a",
                      borough="Manhattan", created_at=now, due_at=now)
        )  # fmt: skip
    db.commit()
    hotspots = find_hotspots(db, 7, None)
    assert len(hotspots) == 1 and hotspots[0]["count"] == 7


def test_stats_are_limited_to_the_officers_department(user, officer):
    report(user)
    report(user, category_key="noise")
    assert user.get("/stats").json()["total"] == 2
    stats = officer.get("/stats").json()
    assert stats["total"] == 1 and stats["by_status"] == {"submitted": 1}


def test_stats_with_resolved_complaints(user, officer):
    path = f"/complaints/{report(user)['id']}"
    officer.patch(path, json={"status": "in_progress"})
    officer.patch(path, json={"status": "resolved"})
    stats = user.get("/stats").json()
    assert (stats["resolved"], stats["on_time_rate"], stats["median_hours"]) == (1, 1.0, 0.0)


def test_admin_changes_a_deadline(user, admin, db):
    body = {"severity": 4, "sla_hours": 10}
    assert user.patch("/categories/roads", json=body).status_code == 403
    assert admin.patch("/categories/roads", json=body).status_code == 200
    assert admin.patch("/categories/roads", json=body | {"sla_hours": 0}).status_code == 422
    assert db.get(Category, "roads").sla_hours == 10


def test_model_metrics_are_the_saved_results(user):
    metrics = user.get("/model-metrics").json()
    assert metrics["category"]["citizen_test"]["sentences"] == 104
