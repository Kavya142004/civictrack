"""The "smart" part of CivicTrack: predictions, duplicates, priority and hotspots."""

import json
import re
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import OPEN_STATUSES, Category, Complaint, ComplaintUpdate
from app.services.geo import distance_m

ARTIFACTS = Path(__file__).parent.parent / "ml" / "artifacts"
DUPLICATE_RADIUS_M = 250
SAME_PROBLEM = 0.45  # 1 means the same text. This limit comes from ml/test_duplicates.py
DANGER_WORDS = {
    "accident", "bleeding", "children", "collapse", "collapsed", "danger", "dangerous", "electric",
    "exposed", "fallen", "fell", "fire", "gas", "hospital", "injured", "injury", "school", "spark",
    "sparking", "sparks", "unsafe", "wheelchair",
}  # fmt: skip


@lru_cache
def load_models() -> dict:
    return {
        "category": joblib.load(ARTIFACTS / "category_model.joblib"),
        "resolution": joblib.load(ARTIFACTS / "resolution_model.joblib"),
    }


@lru_cache
def load_metrics() -> dict:
    return {
        "category": json.loads((ARTIFACTS / "category_metrics.json").read_text()),
        "resolution": json.loads((ARTIFACTS / "resolution_metrics.json").read_text()),
        "duplicates": json.loads((ARTIFACTS / "duplicate_metrics.json").read_text()),
    }


def suggest_categories(meaning: np.ndarray, count: int = 3) -> list[dict]:
    """``meaning`` is the row of numbers that ``embed`` made from the text."""
    model = load_models()["category"]
    probabilities = model.predict_proba([meaning])[0]
    best = np.argsort(-probabilities)[:count]
    return [
        {"key": model.classes_[i], "probability": round(float(probabilities[i]), 3)} for i in best
    ]


def solved_in_7_days(category: str, borough: str, when: datetime) -> float:
    row = pd.DataFrame(
        [
            {
                "category": category,
                "borough": borough,
                "weekday": str(when.weekday()),
                "hour_block": str(when.hour // 6),
            }
        ]
    )
    return round(float(load_models()["resolution"].predict_proba(row)[0, 1]), 3)


def calculate_priority(severity: int, text: str, supporters: int) -> tuple[int, str]:
    """A simple score out of 100 that an officer can check by hand:
    category severity (up to 60) + danger words (20) + supporters (2 each, up to 20)."""
    score = severity * 12
    if DANGER_WORDS & set(re.findall(r"[a-z]+", text.lower())):
        score += 20
    score += min(supporters * 2, 20)
    if score >= 80:
        return score, "critical"
    if score >= 56:
        return score, "high"
    return score, "medium" if score >= 36 else "low"


def find_duplicates(db: Session, meaning: np.ndarray, lat: float, lon: float) -> list[Complaint]:
    """Open complaints within 250 m with a similar meaning, also when somebody chose another category."""
    margin = 0.004  # degrees, a bit more than 250 m, so the database index removes far rows
    distance = Complaint.embedding.cosine_distance(meaning)
    nearby = db.scalars(
        select(Complaint)
        .where(
            Complaint.status.in_(OPEN_STATUSES),
            Complaint.latitude.between(lat - margin, lat + margin),
            Complaint.longitude.between(lon - margin, lon + margin),
            distance <= 1 - SAME_PROBLEM,
        )
        .order_by(distance)
        .limit(20)
    )
    return [
        c for c in nearby
        if distance_m(lat, lon, c.latitude, c.longitude) <= DUPLICATE_RADIUS_M
    ][:3]  # fmt: skip


def find_solved_before(db: Session, complaint: Complaint) -> list[Complaint]:
    """Similar complaints in the whole city that a person solved with a message, the most similar first."""
    distance = Complaint.embedding.cosine_distance(complaint.embedding)
    return db.scalars(
        select(Complaint)
        .where(
            Complaint.id != complaint.id,
            Complaint.status.in_(("resolved", "closed")),
            Complaint.updates.any(
                (ComplaintUpdate.status == "resolved") & (ComplaintUpdate.message != "")
            ),
            distance <= 1 - SAME_PROBLEM,
        )
        .order_by(distance)
        .limit(3)
    ).all()


def find_hotspots(db: Session, days: int, category: str | None) -> list[dict]:
    """DBSCAN groups complaints that are close together: at least 6 within 200 m."""
    since = datetime.now(UTC) - timedelta(days=days)
    query = (
        select(Complaint.latitude, Complaint.longitude, Category.name)
        .join(Category)
        .where(Complaint.created_at >= since, Complaint.status != "rejected")
    )
    if category:
        query = query.where(Complaint.category_key == category)
    rows = db.execute(query).all()
    if len(rows) < 6:
        return []
    data = pd.DataFrame(rows, columns=["latitude", "longitude", "category"])
    points = np.radians(data[["latitude", "longitude"]].to_numpy())
    earth_radius_m = 6_371_000
    model = DBSCAN(
        eps=200 / earth_radius_m, min_samples=6, metric="haversine", algorithm="ball_tree"
    )
    data["cluster"] = model.fit_predict(points)
    hotspots = []
    for _, group in data[data["cluster"] >= 0].groupby("cluster"):
        hotspots.append(
            {
                "latitude": round(group["latitude"].mean(), 5),
                "longitude": round(group["longitude"].mean(), 5),
                "count": len(group),
                "main_category": group["category"].mode()[0],
            }
        )
    return sorted(hotspots, key=lambda h: -h["count"])[:15]
