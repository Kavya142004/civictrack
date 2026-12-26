"""City sensors: list, details with the last readings, and administration."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import AdminUser, CurrentUser, Db
from app.api.schemas import ApiModel
from app.core.errors import NotFound
from app.db.models import SENSOR_KINDS, Reading, Sensor
from app.services import sensors as service
from app.services.audit import add_audit_log
from app.services.complaints import check_location

router = APIRouter(prefix="/sensors", tags=["Sensors"])


class SensorIn(BaseModel):
    name: Annotated[str, Field(min_length=3, max_length=60)]
    kind: Literal[SENSOR_KINDS]
    address: Annotated[str, Field(min_length=3, max_length=200)]
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]


class SensorOut(ApiModel):
    id: int
    name: str
    kind: str
    address: str
    borough: str
    latitude: float
    longitude: float
    is_simulated: bool
    last_value: float | None
    battery: int | None
    last_seen_at: datetime | None
    # Added from the kind of the sensor
    kind_name: str
    unit: str
    limit: float
    high_is_bad: bool
    state: str  # waiting (no message yet), offline, problem, ok


def describe(sensor: Sensor) -> dict:
    kind = service.KINDS[sensor.kind]
    state = "problem" if sensor.has_problem else "ok"
    if sensor.last_seen_at is None:
        state = "waiting"
    elif sensor.last_seen_at < datetime.now(UTC) - service.OFFLINE_AFTER:
        state = "offline"
    columns = {
        name: getattr(sensor, name) for name in SensorOut.model_fields if hasattr(sensor, name)
    }
    return columns | {
        "kind_name": kind.name, "unit": kind.unit, "limit": kind.limit,
        "high_is_bad": kind.high_is_bad, "state": state,
    }  # fmt: skip


def get_sensor(db: Db, sensor_id: int) -> Sensor:
    sensor = db.get(Sensor, sensor_id)
    if sensor is None:
        raise NotFound("Sensor not found.")
    return sensor


@router.get("", response_model=list[SensorOut])
def list_sensors(_: CurrentUser, db: Db):
    return [describe(sensor) for sensor in db.scalars(select(Sensor).order_by(Sensor.name))]


@router.get("/{sensor_id}")
def read(
    sensor_id: int, _: CurrentUser, db: Db, hours: Annotated[int, Query(ge=1, le=168)] = 24
) -> dict:
    """At most 96 points for the chart: the average of each part of the time."""
    sensor = get_sensor(db, sensor_id)
    since = datetime.now(UTC) - timedelta(hours=hours)
    part = func.date_bin(timedelta(hours=hours) / 96, Reading.created_at, since).label("time")
    rows = db.execute(
        select(part, func.avg(Reading.value))
        .where(Reading.sensor_id == sensor.id, Reading.created_at > since)
        .group_by(part)
        .order_by(part)
    ).all()
    points = [(time, round(float(value), 1)) for time, value in rows]
    complaint = service.current_complaint(db, sensor)
    return {
        **SensorOut(**describe(sensor)).model_dump(),
        "readings": [{"time": time, "value": value} for time, value in points],
        "hours_until_limit": None
        if sensor.has_problem
        else service.hours_until_limit(points, service.KINDS[sensor.kind]),
        "complaint": complaint
        and {"id": complaint.id, "title": complaint.title, "status": complaint.status},
    }


@router.post("", status_code=201)
def create(body: SensorIn, admin: AdminUser, db: Db) -> dict:
    sensor = Sensor(**body.model_dump(), borough=check_location(body.latitude, body.longitude))
    db.add(sensor)
    db.flush()
    add_audit_log(db, admin, "sensor.created", sensor.name)
    db.commit()
    return {"id": sensor.id, "key": service.make_key(sensor.id, sensor.key_version)}


@router.post("/{sensor_id}/new-key")
def new_key(sensor_id: int, admin: AdminUser, db: Db) -> dict:
    """For a stolen or lost sensor: from now on the old key is refused."""
    sensor = get_sensor(db, sensor_id)
    sensor.key_version += 1
    add_audit_log(db, admin, "sensor.new_key", sensor.name)
    db.commit()
    return {"id": sensor.id, "key": service.make_key(sensor.id, sensor.key_version)}


@router.delete("/{sensor_id}", status_code=204)
def remove(sensor_id: int, admin: AdminUser, db: Db) -> None:
    """The complaints of the sensor stay."""
    sensor = get_sensor(db, sensor_id)
    add_audit_log(db, admin, "sensor.deleted", sensor.name)
    db.delete(sensor)
    db.commit()
