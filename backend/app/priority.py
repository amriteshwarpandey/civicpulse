"""Priority is a sum of named parts, so staff can see why one fault outranks another."""

import math
from datetime import datetime, timedelta

from app.categories import CATEGORIES

MAX = {
    "Hazard": 40,
    "People reporting": 20,
    "Waiting time": 15,
    "Sensitive place nearby": 15,
    "Keeps coming back": 10,
}
PLACE_RADIUS_M = 200
RECURRENCE_RADIUS_M = 60
RECURRENCE_WINDOW = timedelta(days=180)


def score(
    category: str, reporters: int, first_reported: datetime, now: datetime,
    nearest_place: tuple[str, float] | None, past_incidents: int,
) -> tuple[int, list[dict]]:  # fmt: skip
    days = max(0.0, (now - first_reported).total_seconds() / 86400)
    parts = [
        ("Hazard", CATEGORIES[category].hazard, CATEGORIES[category].label),
        # Each doubling of reporters adds 6, so a crowd matters but cannot drown out danger.
        ("People reporting", 6 * math.log2(max(1, reporters)), f"{reporters} reported it"),
        ("Waiting time", days * 1.5, f"{days:.0f} days old"),
    ]
    if nearest_place:
        name, metres = nearest_place
        parts.append(
            ("Sensitive place nearby", 15 * (1 - metres / PLACE_RADIUS_M) + 3, f"{name}, {metres:.0f} m away")
        )
    if past_incidents:
        parts.append(("Keeps coming back", 4 * past_incidents, f"{past_incidents} earlier here"))
    factors = [
        {"name": name, "points": round(min(MAX[name], points)), "max": MAX[name], "detail": detail}
        for name, points, detail in parts
    ]
    return min(100, sum(f["points"] for f in factors)), factors


def time_to_fix(priority: int) -> timedelta:
    if priority >= 65:
        return timedelta(hours=24)
    if priority >= 45:
        return timedelta(days=3)
    return timedelta(days=7) if priority >= 25 else timedelta(days=14)
