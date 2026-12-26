import json
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from pathlib import Path


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance between two points on Earth in metres (haversine formula)."""
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * asin(sqrt(a))


@lru_cache
def load_boroughs() -> dict[str, list]:
    path = Path(__file__).parent.parent / "data" / "boroughs.json"
    features = json.loads(path.read_text())["features"]
    return {
        f["properties"]["name"]: [polygon[0] for polygon in f["geometry"]["coordinates"]]
        for f in features
    }


def is_inside(lon: float, lat: float, ring: list) -> bool:
    """Ray casting: count how many edges a ray going right crosses. Odd means inside."""
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def find_borough(lat: float, lon: float) -> str | None:
    for name, rings in load_boroughs().items():
        if any(is_inside(lon, lat, ring) for ring in rings):
            return name
    return None
