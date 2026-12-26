import json
import time
from datetime import UTC, datetime, timedelta
from itertools import count

import pytest

from app.core.errors import AppError
from app.db.models import Category, Complaint, Notification, Sensor
from app.db.session import get_sessionmaker
from app.seed import add_categories
from app.services.sensors import (
    KINDS,
    check_sensors,
    hours_until_limit,
    make_key,
    read_message,
    sign,
)

BIN = {"name": "Bin Broadway", "kind": "bin", "address": "Broadway 1500",
       "latitude": 40.7580, "longitude": -73.9855}  # fmt: skip


@pytest.fixture(autouse=True)
def categories(db):
    add_categories(db)
    db.commit()


@pytest.fixture
def sanitation(db, make_account):
    department = db.get(Category, "sanitation").department_id
    return make_account("anna@example.com", "officer", department_id=department)


@pytest.fixture
def bin_(admin):
    """A garbage bin that can send values."""
    created = admin.post("/sensors", json=BIN)
    assert created.status_code == 201, created.text
    return Bin(**created.json())


class Bin:
    def __init__(self, id: int, key: str):
        self.id, self.key, self.numbers = id, key, count(int(time.time()))

    def message(self, value, **changes) -> bytes:
        body = json.dumps(
            {"n": next(self.numbers), "value": value, "battery": 90} | changes
        ).encode()
        return f"{sign(self.key, body)} ".encode() + body

    def send(self, *values) -> None:
        """Every message gets a new session, in the same way as in the listener."""
        for value in values:
            with get_sessionmaker()() as db:
                read_message(db, f"civictrack/{self.id}/reading", self.message(value))


def complaints(db) -> list[Complaint]:
    db.expire_all()
    return db.query(Complaint).order_by(Complaint.id).all()


def test_only_admins_manage_sensors(user, sanitation, admin):
    for account in (user, sanitation):
        assert account.post("/sensors", json=BIN).status_code == 403
    outside = BIN | {"latitude": 28.61, "longitude": 77.20}
    assert admin.post("/sensors", json=outside).status_code == 400
    assert admin.post("/sensors", json=BIN | {"kind": "toaster"}).status_code == 422


def test_reading_is_saved_and_shown(user, bin_, db):
    assert user.get("/sensors").json()[0]["state"] == "waiting"
    bin_.send(20, 21.5)
    sensor = user.get(f"/sensors/{bin_.id}").json()
    assert (sensor["state"], sensor["last_value"], sensor["battery"]) == ("ok", 21.5, 90)
    assert sensor["readings"][-1]["value"] in (20.8, 21.5)
    assert "key" not in str(sensor)


def test_wrong_messages_are_refused(admin, bin_, db):
    topic = f"civictrack/{bin_.id}/reading"
    good = bin_.message(20)
    read_message(db, topic, good)
    other = Bin(bin_.id, "another key")
    wrong = [
        (topic, good),  # the same message again
        (topic, bin_.message(20, n=5)),  # an old number
        (topic, other.message(99)),  # signed with a wrong key
        (topic, good.replace(b"20", b"99")),  # changed on the way
        (topic, bin_.message(float("nan"))),
        (topic, bin_.message("full")),
        (topic, bin_.message(20, battery=900)),
        (topic, b"hello"),
        (topic, "ü {}".encode()),
        ("civictrack/999/reading", bin_.message(20)),
        ("civictrack", bin_.message(20)),
    ]
    for wrong_topic, payload in wrong:
        db.rollback()
        with pytest.raises(AppError):
            read_message(db, wrong_topic, payload)
    db.rollback()
    assert db.get(Sensor, bin_.id).last_value == 20

    new = admin.post(f"/sensors/{bin_.id}/new-key").json()
    assert new["key"] == make_key(bin_.id, 2) != bin_.key
    with pytest.raises(AppError, match="signature"):
        bin_.send(20)


def test_one_strange_value_is_not_a_problem(bin_, db):
    bin_.send(20, 99, 21, 95, 96, 22)
    assert complaints(db) == []


def test_full_bin_makes_one_complaint_and_confirms_the_repair(bin_, sanitation, db):
    bin_.send(70, 90, 91, 92, 93, 94)
    [complaint] = complaints(db)
    assert complaint.title == "Garbage bin is almost full: Bin Broadway"
    assert (complaint.category_key, complaint.reporter_id) == ("sanitation", None)
    details = sanitation.get(f"/sensors/{bin_.id}").json()
    assert details["complaint"]["id"] == complaint.id and details["hours_until_limit"] is None
    path = f"/complaints/{complaint.id}"
    assert sanitation.get(path).json()["sensor"] == {"id": bin_.id, "name": "Bin Broadway"}
    assert "Garbage bin" in sanitation.get("/notifications").json()["items"][0]["body"]

    # Resolved, but the bin is still full: open again
    sanitation.patch(path, json={"status": "in_progress"})
    sanitation.patch(path, json={"status": "resolved"})
    bin_.send(95, 95)
    assert complaints(db)[0].status == "resolved"
    bin_.send(95)
    assert complaints(db)[0].status == "in_progress"

    # Now somebody really emptied it: closed without a citizen
    sanitation.patch(path, json={"status": "resolved"})
    bin_.send(5, 5, 5)
    [complaint] = complaints(db)
    assert complaint.status == "closed" and complaint.resolved_at is not None
    assert complaint.updates[-1].message == "The sensor confirms the repair: 5 % full."

    bin_.send(90, 90, 90)  # the next time it is a new problem
    assert len(complaints(db)) == 2


def test_rejected_complaint_does_not_come_back_every_minute(bin_, sanitation, db):
    bin_.send(90, 90, 90)
    path = f"/complaints/{complaints(db)[0].id}"
    sanitation.patch(path, json={"status": "rejected", "message": "Emptied every evening."})
    bin_.send(91, 92, 93, 94)
    assert len(complaints(db)) == 1


def test_sensor_confirms_the_report_of_a_citizen(user, bin_, db):
    report = {"title": "Trash can is overflowing", "description": "The garbage bin is completely full.",
              "category_key": "sanitation", "address": "Broadway 1500",
              "latitude": 40.7581, "longitude": -73.9856}  # fmt: skip
    first = user.post("/complaints", json=report).json()
    bin_.send(90, 90, 90)
    [complaint] = complaints(db)
    assert complaint.id == first["id"] and complaint.sensor_id == bin_.id
    assert "confirms this: 90 % full" in complaint.updates[-1].message


def test_silent_sensor_is_reported_once(admin, bin_, db):
    bin_.send(20)
    assert check_sensors(db) == 0
    db.get(Sensor, bin_.id).last_seen_at = datetime.now(UTC) - timedelta(minutes=20)
    db.commit()
    assert (check_sensors(db), check_sensors(db)) == (1, 0)
    assert admin.get(f"/sensors/{bin_.id}").json()["state"] == "offline"
    assert (
        db.query(Notification).filter(Notification.title.contains("stopped sending")).count() == 1
    )


def test_forecast_needs_a_clear_trend():
    now = datetime.now(UTC)

    def series(values):
        return [
            (now - timedelta(minutes=30 * (len(values) - i - 1)), v) for i, v in enumerate(values)
        ]

    # 5 % in half an hour, 35 % are missing. The time before the last emptying does not count.
    assert (
        hours_until_limit(series([80, 90, 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50]), KINDS["bin"])
        == 3.5
    )
    assert hours_until_limit(series([20, 21, 19, 22, 20, 19, 21, 20]), KINDS["bin"]) is None
    assert hours_until_limit(series([42] * 10), KINDS["light"]) is None
    assert KINDS["light"].judge(0) == "bad" and KINDS["light"].judge(42) == "good"


def test_deleting_a_sensor_keeps_the_complaint(admin, bin_, db):
    bin_.send(90, 90, 90)
    assert admin.delete(f"/sensors/{bin_.id}").status_code == 204
    assert complaints(db)[0].sensor_id is None
