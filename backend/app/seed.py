"""Demo data: 1,500 real NYC 311 complaints from October 2013.

The dates are moved forward by whole days, so the newest complaint is from today and
the dashboards have something to show. Everything else (type, place, how long it took
to solve) is real. 900 rows are a random sample of the city and 600 are from upper
Manhattan and the Bronx, so the hotspot map has a dense area to work with. Ratings and supporters are left empty because 311 does not have them.
"""

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import (
    Category,
    Complaint,
    ComplaintUpdate,
    Department,
    Reading,
    Sensor,
    User,
)
from app.ml.categories import CATEGORIES
from app.ml.sentences import embed
from app.services.geo import find_borough
from app.services.intelligence import calculate_priority

DEPARTMENTS = {
    "Transport": ["roads", "streetlights", "traffic"],
    "Sanitation": ["sanitation"],
    "Water and Sewer": ["water", "sewer"],
    "Housing": ["housing"],
    "Parks": ["parks"],
    "Health and Environment": ["health", "environment"],
    "Public Safety": ["noise", "parking", "safety"],
}
# Written for the demo: solved complaints with an answer, so that "Solved before" has something to show
SOLVED = [
    ("Deep hole in the bike lane", "The front wheel falls into it.", "roads",
     "Filled with cold asphalt the same day. A permanent repair with hot asphalt follows in spring."),
    ("Road surface is broken after the pipe work", "Loose stones and a sharp edge.", "roads",
     "The contractor had to repair the surface again. It took four days."),
    ("Curb is broken at the bus stop", "People stumble when they get off the bus.", "roads",
     "Two curb stones were replaced and the place was closed with barriers for one night."),
    ("The whole block is dark at night", "Five street lamps are off.", "streetlights",
     "A fuse in the cabinet at the corner was broken. Check the cabinet first when several lamps are off."),
    ("Street lamp flickers all night", "It goes on and off every few seconds.", "streetlights",
     "The lamp was replaced by an LED."),
    ("Traffic signal does not change", "It is red in all directions.", "traffic",
     "Restarted the controller. The police directed the traffic for 40 minutes."),
    ("Stop sign is missing", "Cars drive through without stopping.", "traffic",
     "New sign from the store at the depot, mounted within two hours."),
]  # fmt: skip
DATA = Path(__file__).parent / "data" / "seed_complaints.csv.gz"


def add_categories(db: Session) -> None:
    for name, keys in DEPARTMENTS.items():
        department = Department(name=name)
        db.add(department)
        db.flush()
        for key in keys:
            db.add(Category(key=key, department_id=department.id, **CATEGORIES[key]))
    db.flush()


# Simulated devices at real places: name, kind, address, latitude, longitude, first value
SENSORS = [
    ("Bin Times Square", "bin", "Broadway and 46th Street", 40.7590, -73.9845, 78),
    ("Bin Union Square", "bin", "Union Square West", 40.7359, -73.9911, 31),
    ("Bin Prospect Park", "bin", "Grand Army Plaza, Brooklyn", 40.6733, -73.9702, 55),
    ("Drain Canal Street", "drain", "Canal Street and Varick Street", 40.7226, -74.0061, 18),
    ("Drain Gowanus", "drain", "3rd Avenue and Carroll Street, Brooklyn", 40.6774, -73.9861, 22),
    ("Lamp Bleecker Street", "light", "Bleecker Street 120", 40.7276, -73.9994, 42),
    ("Lamp Queens Plaza", "light", "Queens Plaza South", 40.7489, -73.9372, 42),
    ("Air South Bronx", "air", "Bruckner Boulevard 500, Bronx", 40.8098, -73.9101, 38),
]


def add_sensors(db: Session, now: datetime) -> None:
    """With readings of the last day, so that the charts are not empty."""
    noise = random.Random(1)
    for name, kind, address, latitude, longitude, value in SENSORS:
        sensor = Sensor(
            name=name, kind=kind, address=address, latitude=latitude, longitude=longitude,
            borough=find_borough(latitude, longitude), is_simulated=True, battery=noise.randint(60, 99),
            last_value=value, last_seen_at=now,
        )  # fmt: skip
        db.add(sensor)
        db.flush()
        for step in range(145):
            part = step / 144
            if kind == "bin":  # fills up from 5 percent to the value of now
                before = 5 + (value - 5) * part + noise.uniform(-0.5, 0.5)
            else:
                before = value + noise.gauss(0, 1 if kind == "light" else 3)
            db.add(Reading(sensor_id=sensor.id, value=round(before, 1),
                           created_at=now - timedelta(days=1) * (1 - part)))  # fmt: skip


def add_solved_examples(db: Session, officer: User, categories: dict, now: datetime) -> None:
    meanings = embed([f"{title} {text}" for title, text, _, _ in SOLVED])
    for i, (title, text, key, solution) in enumerate(SOLVED):
        created_at = now - timedelta(days=20 + 3 * i)
        score, priority = calculate_priority(categories[key].severity, text, 0)
        complaint = Complaint(
            title=title, description=text, embedding=meanings[i], category_key=key, status="closed",
            priority=priority, priority_score=score, latitude=40.73 + i / 200, longitude=-73.98,
            address="Demo address", borough="Manhattan", assignee_id=officer.id,
            created_at=created_at, due_at=created_at + timedelta(days=4),
            resolved_at=created_at + timedelta(days=2), escalated=True,
        )  # fmt: skip
        complaint.updates = [
            ComplaintUpdate(status="submitted", created_at=created_at),
            ComplaintUpdate(status="resolved", message=solution, author_id=officer.id,
                            created_at=complaint.resolved_at),
        ]  # fmt: skip
        db.add(complaint)


def run(db: Session, password: str) -> list[str]:
    if db.scalar(select(Department).limit(1)):
        return []
    add_categories(db)
    transport = db.scalar(select(Department).where(Department.name == "Transport"))
    password_hash = hash_password(password)
    accounts = [
        User(email="citizen@civictrack.dev", full_name="Demo Citizen", role="citizen"),
        User(email="officer@civictrack.dev", full_name="Demo Officer", role="officer",
             department_id=transport.id),
        User(email="admin@civictrack.dev", full_name="Demo Admin", role="admin"),
    ]  # fmt: skip
    for account in accounts:
        account.password_hash = password_hash
    db.add_all(accounts)
    db.flush()

    data = pd.read_csv(DATA, parse_dates=["created_at", "closed_at"])
    now = datetime.now(UTC)
    move = timedelta(days=(now.replace(tzinfo=None) - data["created_at"].max()).days)
    categories = {c.key: c for c in db.scalars(select(Category))}
    # Many complaints have the same official text, so each different text is calculated only once
    data["text"] = data["complaint_type"] + ": " + data["descriptor"]
    different = data["text"].unique().tolist()
    meanings = dict(zip(different, embed(different), strict=True))
    for row in data.itertuples():
        category = categories[row.category]
        created_at = (row.created_at + move).to_pydatetime().replace(tzinfo=UTC)
        resolved_at = None
        if pd.notna(row.closed_at):
            resolved_at = (row.closed_at + move).to_pydatetime().replace(tzinfo=UTC)
        title = row.descriptor.strip().capitalize()[:120]
        description = row.text
        score, priority = calculate_priority(category.severity, description, 0)
        complaint = Complaint(
            title=title,
            description=description,
            embedding=meanings[description],
            category_key=category.key,
            status="closed" if resolved_at else "submitted",
            priority=priority,
            priority_score=score,
            latitude=row.latitude,
            longitude=row.longitude,
            address=str(row.address).title(),
            borough=find_borough(row.latitude, row.longitude) or row.borough,
            created_at=created_at,
            due_at=created_at + timedelta(hours=category.sla_hours),
            resolved_at=resolved_at,
            escalated=True,  # old deadlines must not send hundreds of notifications
        )
        complaint.updates.append(ComplaintUpdate(status="submitted", created_at=created_at))
        if resolved_at:
            complaint.updates.append(ComplaintUpdate(status="closed", created_at=resolved_at))
        db.add(complaint)
    add_solved_examples(db, accounts[1], categories, now)
    add_sensors(db, now)
    db.commit()
    return [account.email for account in accounts]
