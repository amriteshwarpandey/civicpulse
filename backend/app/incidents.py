"""The life of an incident: created or joined by reports, prioritised, then worked to a close."""

import threading
from contextlib import contextmanager, nullcontext
from datetime import timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.categories import CATEGORIES
from app.core.db import utcnow
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.realtime import hub
from app.geo import cells_around, within
from app.matching import best_match, running_mean
from app.models import (
    Department,
    Incident,
    IncidentEvent,
    Notification,
    Place,
    Report,
    User,
    WorkOrder,
)
from app.priority import PLACE_RADIUS_M, RECURRENCE_RADIUS_M, RECURRENCE_WINDOW, score, time_to_fix

ACTIVE = ("open", "acknowledged", "in_progress")
TRANSITIONS = {
    "open": {"acknowledged", "in_progress", "closed"},
    "acknowledged": {"in_progress", "closed"},
    "in_progress": {"resolved", "acknowledged"},
    "resolved": {"closed", "open"},
    "closed": set(),
}
STATUS_TEXT = {
    "open": "was reopened",
    "acknowledged": "was accepted by the department",
    "in_progress": "is being repaired",
    "resolved": "was repaired",
    "closed": "was closed",
}
REOPEN_WINDOW = timedelta(days=14)
_sqlite_lock = threading.RLock()


@contextmanager
def area_lock(db: Session, lat: float, lon: float):
    """Make reports about the same spot wait for each other until this transaction ends.

    Without it, two photos of one new pothole that arrive together would both find nothing nearby
    and both open an incident. Cells are locked in sorted order, so two waiters cannot deadlock.
    """
    postgres = db.get_bind().dialect.name == "postgresql"
    with nullcontext() if postgres else _sqlite_lock:
        if postgres:
            for cell in cells_around(lat, lon):
                db.execute(text("SELECT pg_advisory_xact_lock(:cell)"), {"cell": cell})
        yield


def file_report(db: Session, report: Report, category: str) -> Incident:
    """Attach a report to an existing incident or open a new one. Commits."""
    with area_lock(db, report.lat, report.lon):
        db.refresh(report, with_for_update=True)
        if report.status == "linked":  # the same task was delivered twice
            return db.get(Incident, report.incident_id)
        nearby = within(
            db,
            select(Incident).where(Incident.category == category, Incident.status.in_(ACTIVE)),
            Incident,
            report.lat,
            report.lon,
            CATEGORIES[category].merge_radius_m,
        )
        incident, why = best_match(category, report.embedding, report.embedding_model, nearby)
        if incident is not None:
            db.refresh(incident, with_for_update=True)
            if incident.status not in ACTIVE:  # closed while we were comparing
                incident = None
        now = utcnow()
        if incident is None:
            incident = Incident(
                category=category,
                lat=report.lat,
                lon=report.lon,
                embedding=report.embedding,
                embedding_model=report.embedding_model,
                created_at=now,
                report_count=0,
            )
            db.add(incident)
            db.flush()
            record(db, incident, "created", report.user_id, {"category": category})
        else:
            report.match = why
            if incident.embedding_model == report.embedding_model:
                incident.embedding = running_mean(incident.embedding, incident.report_count, report.embedding)
            record(db, incident, "report", report.user_id, why)
        report.status, report.incident_id = "linked", incident.id
        incident.report_count += 1
        incident.last_reported_at = now
        db.flush()
        incident.reporter_count = db.scalar(
            select(func.count(func.distinct(Report.user_id))).where(Report.incident_id == incident.id)
        )
        reprioritise(db, incident)
        issue_work_order(db, incident)
        db.commit()
    hub.publish("incidents", {"type": "incident", "id": incident.id, "status": incident.status})
    hub.publish(f"user:{report.user_id}", {"type": "report", "id": report.id, "status": "linked"})
    return incident


def reprioritise(db: Session, incident: Incident) -> None:
    places = within(db, select(Place), Place, incident.lat, incident.lon, PLACE_RADIUS_M)
    earlier = within(
        db,
        select(Incident).where(
            Incident.category == incident.category,
            Incident.id != incident.id,
            Incident.status.in_(("resolved", "closed")),
            Incident.created_at > utcnow() - RECURRENCE_WINDOW,
        ),
        Incident,
        incident.lat,
        incident.lon,
        RECURRENCE_RADIUS_M,
    )
    nearest = (places[0][0].name, places[0][1]) if places else None
    incident.priority, incident.priority_factors = score(
        incident.category, incident.reporter_count, incident.created_at, utcnow(), nearest, len(earlier)
    )


def issue_work_order(db: Session, incident: Incident) -> None:
    due = incident.created_at + time_to_fix(incident.priority)
    order = db.scalar(select(WorkOrder).where(WorkOrder.incident_id == incident.id))
    if order:
        order.due_at = min(order.due_at, due)  # a deadline only ever moves closer
        return
    for department in db.scalars(select(Department).order_by(Department.name)):
        if incident.category in department.categories:
            db.add(WorkOrder(incident_id=incident.id, department_id=department.id, due_at=due))
            return


def record(db: Session, incident: Incident, kind: str, actor_id: str | None, detail: dict | None) -> None:
    last = db.scalar(select(func.max(IncidentEvent.seq)).where(IncidentEvent.incident_id == incident.id))
    db.add(
        IncidentEvent(
            incident_id=incident.id, seq=(last or 0) + 1, kind=kind, actor_id=actor_id, detail=detail or {}
        )
    )
    db.flush()


def locked(db: Session, incident_id: str) -> Incident:
    incident = db.scalar(select(Incident).where(Incident.id == incident_id).with_for_update())
    if incident is None:
        raise NotFound("Incident not found.")
    return incident


def may_manage(db: Session, user: User, incident: Incident) -> bool:
    if user.role == "admin":
        return True
    owner = db.scalar(select(WorkOrder.department_id).where(WorkOrder.incident_id == incident.id))
    return user.role == "staff" and user.department_id is not None and user.department_id == owner


def change_status(db: Session, user: User, incident_id: str, expected: str, new: str, note: str) -> Incident:
    """`expected` is the status the person saw, so two people cannot overwrite each other."""
    incident = locked(db, incident_id)
    manages = may_manage(db, user, incident)
    if not manages:
        reported = db.scalar(
            select(Report.id).where(Report.incident_id == incident.id, Report.user_id == user.id).limit(1)
        )
        recent = incident.resolved_at and utcnow() - incident.resolved_at < REOPEN_WINDOW
        if not (new == "open" and reported and recent):
            raise Forbidden("Only the responsible department can change this incident.")
    if incident.status != expected:
        raise Conflict(f"Someone else already changed this incident to '{incident.status}'.")
    if new not in TRANSITIONS[incident.status]:
        raise Conflict(f"An incident cannot go from '{incident.status}' to '{new}'.")
    old, incident.status = incident.status, new
    if new == "resolved":
        incident.resolved_at = utcnow()
    elif new == "open":
        incident.resolved_at = None
    record(db, incident, "status", user.id, {"from": old, "to": new, "note": note})
    message = f"{CATEGORIES[incident.category].label} {STATUS_TEXT[new]}."
    reporters = db.scalars(select(Report.user_id).where(Report.incident_id == incident.id).distinct()).all()
    for user_id in reporters:
        if user_id != user.id:
            db.add(Notification(user_id=user_id, incident_id=incident.id, message=message))
    db.commit()
    hub.publish("incidents", {"type": "incident", "id": incident.id, "status": new})
    for user_id in reporters:
        hub.publish(
            f"user:{user_id}", {"type": "notification", "message": message, "incident_id": incident.id}
        )
    return incident


def assign(db: Session, user: User, incident_id: str, assignee_id: str | None) -> Incident:
    incident = locked(db, incident_id)
    if not may_manage(db, user, incident):
        raise Forbidden("Only the responsible department can assign this incident.")
    order = db.scalar(select(WorkOrder).where(WorkOrder.incident_id == incident.id))
    if order is None:
        raise Conflict("No department is responsible for this kind of fault yet.")
    name = None
    if assignee_id:
        assignee = db.get(User, assignee_id)
        if assignee is None or assignee.department_id != order.department_id:
            raise Conflict("The assignee must work in the responsible department.")
        name = assignee.name
    order.assignee_id = assignee_id
    record(db, incident, "assigned", user.id, {"assignee": name})
    db.commit()
    hub.publish("incidents", {"type": "incident", "id": incident.id, "status": incident.status})
    return incident
