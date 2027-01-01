"""Decide whether a new report shows a fault that is already known."""

from app.categories import CATEGORIES
from app.vision.analyser import similarity

# Measured on 30 street photos: two different scenes of one kind of fault are typically 0.78 alike
# (90% are below 0.85), and two views of one scene are typically 0.91 alike (90% are above 0.84).
# The fallback vector spreads wider. Both ranges are stretched to 0-1 before they are mixed.
RANGES = {"clip-vit-b32": (0.74, 0.92), "basic-v1": (0.20, 0.95)}
DISTANCE_WEIGHT, LOOK_WEIGHT = 0.6, 0.4
THRESHOLD = 0.5


def match_score(category: str, metres: float, look: float | None, model: str) -> dict:
    """Score 0-1 from distance and looks. Distance leads, because one pothole photographed from two
    sides looks different, while two potholes on two streets look the same."""
    near = max(0.0, 1 - metres / CATEGORIES[category].merge_radius_m)
    if look is None:
        total, alike = near, None
    else:
        low, high = RANGES[model]
        alike = min(1.0, max(0.0, (look - low) / (high - low)))
        total = DISTANCE_WEIGHT * near + LOOK_WEIGHT * alike
    return {
        "score": round(total, 3),
        "metres": round(metres, 1),
        "similarity": None if look is None else round(look, 3),
        "merged": total >= THRESHOLD,
    }


def best_match(category: str, embedding: list[float], model: str, candidates: list[tuple]):
    """`candidates` are (incident, metres). Returns (incident or None, explanation or None)."""
    best, why = None, None
    for incident, metres in candidates:
        comparable = incident.embedding and incident.embedding_model == model
        look = similarity(embedding, incident.embedding) if comparable else None
        result = match_score(category, metres, look, model)
        if why is None or result["score"] > why["score"]:
            best, why = incident, result
    return (best if why and why["merged"] else None), why


def running_mean(mean: list[float], count: int, new: list[float]) -> list[float]:
    return [round((m * count + n) / (count + 1), 5) for m, n in zip(mean, new, strict=True)]
