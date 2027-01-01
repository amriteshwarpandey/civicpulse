"""Load a demo city: python -m app.seed

The photos are drawn, not taken, so they are filed with a chosen category. Real photos go through
the image model.
"""

import io
import random
from datetime import timedelta

from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy import select

from app.categories import CATEGORIES
from app.config import settings
from app.core.db import SessionLocal, new_id, utcnow
from app.core.security import hash_password
from app.incidents import file_report, issue_work_order, reprioritise
from app.models import Department, Incident, IncidentEvent, Place, Report, User
from app.storage import get_store
from app.vision.analyser import get_analyser

PASSWORD = "demo-password"
CENTRE = (18.5204, 73.8567)  # Pune
DEPARTMENTS = {
    "Roads": ["pothole", "manhole"],
    "Water and drainage": ["water_leak"],
    "Street lighting": ["streetlight"],
    "Sanitation": ["garbage"],
}
PLACES = [
    ("City Hospital", "hospital", 18.5219, 73.8571),
    ("Model Primary School", "school", 18.5152, 73.8489),
    ("Central Bus Stand", "transit", 18.5287, 73.8740),
]
NOTES = {
    "manhole": ["Cover is missing, someone put a branch in it", "Open since last night, very dangerous"],
    "water_leak": ["Water has been running since morning", "Road is flooded near the corner"],
    "pothole": ["Two scooters fell here this week", "Getting bigger after the rain"],
    "streetlight": ["Whole stretch is dark after 7 pm", "Light flickers and then goes off"],
    "garbage": ["Not collected for four days", "Stray dogs are spreading it everywhere"],
}


def draw(category: str, rng: random.Random) -> bytes:
    """A simple street scene with the fault in it."""
    night = category == "streetlight"
    sky, road = ((24, 30, 52), (38, 40, 46)) if night else ((186, 205, 216), (98, 100, 104))
    image = Image.new("RGB", (800, 600), sky)
    d = ImageDraw.Draw(image)
    for x in range(-40, 800, 130):
        top = rng.randint(90, 210)
        shade = rng.randint(28, 48) if night else rng.randint(140, 190)
        d.rectangle((x, top, x + 118, 330), fill=(shade, shade - 6, shade - 10))
    d.rectangle((0, 320, 800, 360), fill=(70, 72, 78) if night else (172, 168, 160))
    d.rectangle((0, 360, 800, 600), fill=road)
    for x in range(0, 800, 160):
        d.rectangle((x + 20, 470, x + 100, 480), fill=(200, 196, 180))
    x, y = rng.randint(280, 480), rng.randint(440, 500)
    if category == "manhole":
        d.ellipse((x - 90, y - 38, x + 90, y + 38), fill=(120, 116, 110))
        d.ellipse((x - 74, y - 29, x + 74, y + 29), fill=(8, 8, 10))
    elif category == "pothole":
        points = [(x + rng.randint(70, 120) * a, y + rng.randint(28, 46) * b)
                  for a, b in ((-1, 0), (-0.7, -0.8), (0, -1), (0.8, -0.7), (1, 0.1), (0.6, 0.9), (-0.2, 1), (-0.8, 0.6))]  # fmt: skip
        d.polygon(points, fill=(52, 46, 42))
    elif category == "water_leak":
        d.ellipse((x - 240, y - 50, x + 240, y + 70), fill=(112, 150, 176))
        for i in range(9):
            d.line((x, y, x + (i - 4) * 26, y - 130 + abs(i - 4) * 18), fill=(214, 232, 242), width=7)
    elif category == "garbage":
        d.rectangle((x - 50, y - 150, x + 50, y), fill=(36, 96, 66))
        for _ in range(26):
            gx, gy, r = x + rng.randint(-150, 150), y + rng.randint(-20, 50), rng.randint(14, 34)
            d.ellipse((gx - r, gy - r, gx + r, gy + r), fill=tuple(rng.randint(30, 210) for _ in range(3)))
    else:
        d.rectangle((x - 6, 120, x + 6, 380), fill=(90, 94, 100))
        d.line((x, 124, x + 90, 104), fill=(90, 94, 100), width=9)
        d.rectangle((x + 70, 98, x + 124, 114), fill=(60, 62, 66))
    out = io.BytesIO()
    image.filter(ImageFilter.GaussianBlur(0.8)).save(out, "JPEG", quality=82)
    return out.getvalue()


def seed() -> None:
    if settings.is_production:
        raise SystemExit("The demo accounts have a public password, so they are not created in production.")
    rng = random.Random(7)
    with SessionLocal() as db:
        if db.scalar(select(Department.id).limit(1)):
            print("Demo data is already there.")
            return
        password = hash_password(PASSWORD)

        def person(
            email: str, name: str, role: str = "citizen", department: Department | None = None
        ) -> User:
            user = User(email=f"{email}@example.com", name=name, role=role, password_hash=password,
                        department_id=department.id if department else None)  # fmt: skip
            db.add(user)
            return user

        departments = [Department(name=n, categories=c) for n, c in DEPARTMENTS.items()]
        db.add_all([*departments, *(Place(name=n, kind=k, lat=a, lon=o) for n, k, a, o in PLACES)])
        db.flush()
        citizens = [
            person("citizen", "Asha Kulkarni"),
            *(person(f"citizen{i}", f"Citizen {i}") for i in range(2, 9)),
        ]
        person("admin", "City Admin", "admin")
        for department in departments:
            slug = department.name.split()[0].lower()
            person(slug, f"{department.name} desk", "staff", department)
            person(f"{slug}2", f"{department.name} crew", "staff", department)
        db.commit()

        analyser, now = get_analyser(), utcnow()
        # (category, d_lat, d_lon, people, days ago, final status)
        scenes = [
            ("manhole", 0.0012, 0.0006, 6, 2, "open"),
            ("water_leak", -0.0049, -0.0081, 4, 1, "in_progress"),
            ("pothole", 0.0085, 0.0170, 5, 9, "acknowledged"),
            # One stretch of road that keeps failing
            ("water_leak", -0.0102, 0.0060, 2, 120, "closed"),
            ("water_leak", -0.0101, 0.0062, 3, 64, "closed"),
            ("pothole", -0.0104, 0.0058, 2, 30, "resolved"),
            ("water_leak", -0.0103, 0.0061, 3, 3, "open"),
        ]
        for _ in range(26):
            days = rng.choice([1, 2, 4, 6, 10, 15, 22, 35, 48])
            scenes.append((
                rng.choice(list(CATEGORIES)), rng.uniform(-0.022, 0.022), rng.uniform(-0.028, 0.028),
                rng.choice([1, 1, 1, 2, 3]), days,
                rng.choice(["resolved", "closed", "resolved", "open"]) if days > 8 else rng.choice(["open", "open", "acknowledged", "in_progress"]),
            ))  # fmt: skip
        for category, d_lat, d_lon, people, days, status in sorted(scenes, key=lambda s: -s[4]):
            jpeg = draw(category, rng)
            vector = analyser.analyse(jpeg)
            incident = None
            for user in rng.sample(citizens, people):
                key = f"{new_id()}.jpg"
                get_store().put(key, jpeg)
                report = Report(
                    user_id=user.id, image_key=key, note=rng.choice(NOTES[category]), chosen_category=category,
                    lat=CENTRE[0] + d_lat + rng.uniform(-3e-5, 3e-5), lon=CENTRE[1] + d_lon + rng.uniform(-3e-5, 3e-5),
                    embedding=vector.embedding, embedding_model=vector.model,
                    predicted_category=None, confidence=None,
                    created_at=now - timedelta(days=days, hours=-rng.random() * 12),
                )  # fmt: skip
                db.add(report)
                db.commit()
                incident = file_report(db, report, category)
            _backdate(db, incident, status, now - timedelta(days=days), rng)
    print(f"Demo city loaded. Password for every account: {PASSWORD}")
    print("  citizen@example.com   reports faults")
    print("  roads@example.com     staff in the Roads department")
    print("  admin@example.com     sees everything")


def _backdate(db, incident: Incident, status: str, created, rng: random.Random) -> None:
    incident.created_at, incident.status = created, status
    incident.last_reported_at = created + timedelta(hours=6)
    if incident.work_order:
        incident.work_order.due_at = created + timedelta(days=14)
    steps = {"acknowledged": 1, "in_progress": 2, "resolved": 3, "closed": 4}.get(status, 0)
    at = created
    for event in db.scalars(select(IncidentEvent).where(IncidentEvent.incident_id == incident.id)):
        event.created_at = at
    names, seq = ["open", "acknowledged", "in_progress", "resolved", "closed"], len(incident.events)
    for i in range(steps):
        at += timedelta(hours=rng.uniform(3, 40))
        at = min(at, utcnow())
        db.add(IncidentEvent(incident_id=incident.id, seq=seq + i + 1, kind="status", created_at=at,
                             detail={"from": names[i], "to": names[i + 1], "note": ""}))  # fmt: skip
        if names[i + 1] == "resolved":
            incident.resolved_at = at
    db.flush()
    reprioritise(db, incident)
    issue_work_order(db, incident)
    db.commit()


if __name__ == "__main__":
    seed()
