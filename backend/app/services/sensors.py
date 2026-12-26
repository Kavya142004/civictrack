"""City sensors: checks their messages, saves the readings and turns problems into complaints.

A sensor sends its value every few seconds over MQTT (see app/sensor_listener.py). One strange value means nothing, so
three bad readings in a row are needed. The same sensor later checks the repair:

    three bad readings   -> a new complaint, or a comment when a citizen already reported the same problem
    officer: "resolved"  -> three good readings close the complaint, three bad readings open it again
"""

import hashlib
import hmac
import json
import math
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import numpy as np
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import OPEN_STATUSES, Complaint, ComplaintUpdate, Reading, Sensor, User
from app.ml.sentences import embed
from app.services.complaints import create_complaint, reference
from app.services.intelligence import find_duplicates
from app.services.notifications import notify

IN_A_ROW = 3
OFFLINE_AFTER = timedelta(minutes=15)
KEEP_READINGS = timedelta(days=7)


class Kind(NamedTuple):
    name: str
    unit: str
    limit: float  # from here on it is a problem
    normal: (
        float  # from here on it is good again. The gap stops a value near the limit from jumping.
    )
    category: str
    problem: str

    @property
    def high_is_bad(self) -> bool:
        return self.limit > self.normal

    def judge(self, value: float) -> str:
        sign = 1 if self.high_is_bad else -1
        if sign * value >= sign * self.limit:
            return "bad"
        return "good" if sign * value <= sign * self.normal else "between"


KINDS = {
    "bin": Kind("Garbage bin", "% full", 85, 50, "sanitation", "Garbage bin is almost full"),
    "drain": Kind("Drain water level", "cm", 60, 40, "sewer", "Water in the drain is too high"),
    "light": Kind("Street light", "watt", 5, 20, "streetlights", "Street light does not work"),
    "air": Kind("Air quality", "µg/m³ PM2.5", 150, 90, "environment", "Air pollution is dangerous"),
}  # fmt: skip


# ---- messages


def make_key(sensor_id: int, version: int) -> str:
    """Every sensor has its own key. It is calculated from the server secret, so the database does not store it."""
    secret = get_settings().jwt_secret.get_secret_value().encode()
    return hmac.new(secret, f"sensor:{sensor_id}:{version}".encode(), hashlib.sha256).hexdigest()


def sign(key: str, body: bytes) -> str:
    return hmac.new(key.encode(), body, hashlib.sha256).hexdigest()


def read_message(db: Session, topic: str, payload: bytes) -> Sensor:
    """A message is ``<signature> <JSON>``, for example ``9f3a... {"n": 1766739600, "value": 82.5, "battery": 97}``.

    ``n`` must grow with every message. So nobody can record an old message and send it again.
    """
    try:
        sensor_id = int(topic.split("/")[1])
        signature, body = payload[:512].split(b" ", 1)
        data = json.loads(body)
        number, value, battery = int(data["n"]), float(data["value"]), data.get("battery")
        if not math.isfinite(value) or not (battery is None or 0 <= int(battery) <= 100):
            raise ValueError("impossible numbers")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError) as error:
        raise AppError("This is not a sensor message.") from error
    # The row is locked, so two messages of one sensor are never handled at the same time
    sensor = db.scalar(select(Sensor).where(Sensor.id == sensor_id).with_for_update())
    if sensor is None:
        raise AppError("Unknown sensor.")
    expected = sign(make_key(sensor.id, sensor.key_version), body)
    if not hmac.compare_digest(expected.encode(), signature):
        raise AppError("The signature is wrong.")
    if number <= sensor.last_number:
        raise AppError("This message is old.")
    sensor.last_number, sensor.battery = number, battery
    add_reading(db, sensor, value, datetime.now(UTC))
    db.commit()
    return sensor


# ---- from readings to complaints


def current_complaint(db: Session, sensor: Sensor) -> Complaint | None:
    return db.scalar(
        select(Complaint)
        .where(Complaint.sensor_id == sensor.id)
        .order_by(Complaint.id.desc())
        .limit(1)
    )


def comment(complaint: Complaint, message: str, status: str | None = None) -> None:
    complaint.status = status or complaint.status
    complaint.updates.append(ComplaintUpdate(status=status, message=message))


def add_reading(db: Session, sensor: Sensor, value: float, now: datetime) -> None:
    db.add(Reading(sensor_id=sensor.id, value=value, created_at=now))
    sensor.last_value, sensor.last_seen_at, sensor.is_offline = value, now, False
    kind = KINDS[sensor.kind]
    result = kind.judge(value)
    sensor.bad_readings = sensor.bad_readings + 1 if result == "bad" else 0
    sensor.good_readings = sensor.good_readings + 1 if result == "good" else 0

    if sensor.bad_readings >= IN_A_ROW:
        if not sensor.has_problem:
            sensor.has_problem = True
            report_problem(db, sensor, kind)
        else:
            check_repair(db, sensor, kind)
    elif sensor.good_readings >= IN_A_ROW and sensor.has_problem:
        sensor.has_problem = False
        confirm_normal(db, sensor, kind)
    elif sensor.good_readings >= IN_A_ROW:
        close_if_resolved(db, sensor, kind)


def show(sensor: Sensor, kind: Kind) -> str:
    return f"{sensor.last_value:g} {kind.unit}"


def report_problem(db: Session, sensor: Sensor, kind: Kind) -> None:
    text = f"{kind.problem}. The sensor {sensor.name} measured {show(sensor, kind)}."
    meaning = embed([f"{kind.problem} {kind.problem}"])[0]
    known = find_duplicates(db, meaning, sensor.latitude, sensor.longitude)
    known = [c for c in known if c.category_key == kind.category and c.sensor_id is None]
    if known:
        known[0].sensor_id = sensor.id
        comment(known[0], f"The sensor {sensor.name} confirms this: {show(sensor, kind)}.")
        return
    create_complaint(
        db, None,
        {"title": f"{kind.problem}: {sensor.name}"[:120], "description": text,
         "category_key": kind.category, "address": sensor.address,
         "latitude": sensor.latitude, "longitude": sensor.longitude, "sensor_id": sensor.id},
    )  # fmt: skip


def check_repair(db: Session, sensor: Sensor, kind: Kind) -> None:
    """The officer says "resolved", but the sensor still measures the problem."""
    complaint = current_complaint(db, sensor)
    if complaint is None or complaint.status != "resolved":
        return
    db.flush()
    since = db.scalar(
        select(func.count()).where(
            Reading.sensor_id == sensor.id, Reading.created_at > complaint.resolved_at
        )
    )
    if since >= IN_A_ROW:
        complaint.resolved_at = None
        comment(complaint, f"The sensor still measures {show(sensor, kind)}.", "in_progress")
        notify(db, complaint.assignee, f"{reference(complaint)} is open again",
               f"The sensor still measures {show(sensor, kind)}.",
               f"/app/complaints/{complaint.id}")  # fmt: skip


def confirm_normal(db: Session, sensor: Sensor, kind: Kind) -> None:
    complaint = current_complaint(db, sensor)
    if complaint is not None and complaint.status in OPEN_STATUSES:
        comment(complaint, f"The sensor measures normal values again: {show(sensor, kind)}.")
    close_if_resolved(db, sensor, kind)


def close_if_resolved(db: Session, sensor: Sensor, kind: Kind) -> None:
    """Without a citizen who can say "it is solved", the sensor confirms the repair."""
    complaint = current_complaint(db, sensor)
    if complaint and complaint.status == "resolved" and complaint.reporter_id is None:
        comment(complaint, f"The sensor confirms the repair: {show(sensor, kind)}.", "closed")


# ---- jobs and forecast


def check_sensors(db: Session) -> int:
    """Runs every five minutes: tell the admins about silent sensors and delete old readings."""
    now = datetime.now(UTC)
    names = db.scalars(
        update(Sensor)
        .where(Sensor.last_seen_at < now - OFFLINE_AFTER, Sensor.is_offline.is_(False))
        .values(is_offline=True)
        .returning(Sensor.name)
    ).all()
    if names:
        for admin in db.scalars(select(User).where(User.role == "admin")):
            notify(
                db,
                admin,
                f"{len(names)} sensor(s) stopped sending",
                ", ".join(names),
                "/app/sensors",
            )
    db.execute(delete(Reading).where(Reading.created_at < now - KEEP_READINGS))
    db.commit()
    return len(names)


def hours_until_limit(readings: list[tuple[datetime, float]], kind: Kind) -> float | None:
    """A straight line through the readings since the last emptying: when does it reach the limit?"""
    if not kind.high_is_bad or len(readings) < 6:
        return None
    values = np.array([value for _, value in readings])
    start = int(len(values) - 1 - np.argmin(values[::-1]))  # the last time it was empty
    values = values[start:]
    if len(values) < 6 or values[-1] >= kind.limit:
        return None
    hours = np.array(
        [(time - readings[-1][0]).total_seconds() / 3600 for time, _ in readings[start:]]
    )
    slope, now = np.polyfit(hours, values, 1)
    # Only a clear trend counts, noise around one value has none
    if slope <= 0 or np.corrcoef(hours, values)[0, 1] < 0.8:
        return None
    return round(max(0.0, (kind.limit - now) / slope), 1)
