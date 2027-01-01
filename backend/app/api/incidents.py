from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import case, func, select

from app.categories import CATEGORIES
from app.core.cache import cache_get, cache_set
from app.core.db import utcnow
from app.core.errors import NotFound, Unauthorized, Unprocessable
from app.core.security import COOKIE, DB, CurrentUser, bearer_token, user_from_token
from app.geo import clusters
from app.incidents import ACTIVE, REOPEN_WINDOW, assign, change_status, may_manage
from app.models import Department, Incident, User, WorkOrder
from app.schemas import (
    AssignIn,
    CategoryName,
    EventOut,
    IncidentDetail,
    IncidentRow,
    PhotoOut,
    Status,
    StatusIn,
    WorkOrderOut,
)

router = APIRouter()


def optional_user(request: Request, db) -> User | None:
    try:
        return user_from_token(db, bearer_token(request) or request.cookies.get(COOKIE))
    except Unauthorized:
        return None


@router.get("/incidents", tags=["incidents"])
def list_incidents(
    db: DB,
    bbox: Annotated[str | None, Query(description="west,south,east,north")] = None,
    category: CategoryName | None = None,
    status: Status | None = None,
    department_id: str | None = None,
    include_closed: bool = False,
    limit: Annotated[int, Query(ge=1, le=1000)] = 300,
) -> list[IncidentRow]:
    """Public list, most urgent first."""
    query = select(Incident)
    if bbox:
        try:
            west, south, east, north = (float(v) for v in bbox.split(","))
        except ValueError as exc:
            raise Unprocessable("bbox must be four numbers: west,south,east,north.") from exc
        query = query.where(Incident.lat.between(south, north), Incident.lon.between(west, east))
    if category:
        query = query.where(Incident.category == category)
    if status:
        query = query.where(Incident.status == status)
    elif not include_closed:
        query = query.where(Incident.status.in_((*ACTIVE, "resolved")))
    if department_id:
        query = query.join(WorkOrder, WorkOrder.incident_id == Incident.id).where(
            WorkOrder.department_id == department_id
        )
    done_last = case((Incident.status.in_(ACTIVE), 0), else_=1)
    return db.scalars(
        query.order_by(done_last, Incident.priority.desc(), Incident.created_at).limit(limit)
    ).all()


@router.get("/incidents/{incident_id}", tags=["incidents"])
def get_incident(incident_id: str, request: Request, db: DB) -> IncidentDetail:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise NotFound("Incident not found.")
    return _detail(db, incident, optional_user(request, db))


def _detail(db, incident: Incident, user: User | None) -> IncidentDetail:
    db.expire(incident)
    manages = bool(user) and may_manage(db, user, incident)
    reporters = {r.user_id for r in incident.reports}
    staff = bool(user) and user.role in ("staff", "admin")
    names = {}
    if staff:  # the public sees what happened, not who did it
        ids = {e.actor_id for e in incident.events if e.actor_id}
        names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(ids)))}
    order = incident.work_order
    resolved = incident.resolved_at
    return IncidentDetail(
        **IncidentRow.model_validate(incident).model_dump(),
        reporter_count=incident.reporter_count,
        priority_factors=incident.priority_factors,
        resolved_at=resolved,
        work_order=WorkOrderOut(
            department=order.department.name,
            department_id=order.department_id,
            assignee=order.assignee.name if order.assignee and staff else None,
            due_at=order.due_at,
        )
        if order
        else None,
        photos=[
            PhotoOut(image_key=r.image_key, note=r.note, match=r.match, created_at=r.created_at)
            for r in incident.reports[:50]
        ],
        events=[
            EventOut(
                seq=e.seq,
                kind=e.kind,
                actor=names.get(e.actor_id),
                detail=e.detail if staff else {k: v for k, v in e.detail.items() if k != "assignee"},
                created_at=e.created_at,
            )
            for e in incident.events
        ],
        can_manage=manages,
        can_reopen=bool(user)
        and incident.status == "resolved"
        and (
            manages or (user.id in reporters and resolved is not None and utcnow() - resolved < REOPEN_WINDOW)
        ),
    )


@router.post("/incidents/{incident_id}/status", tags=["incidents"])
def set_status(incident_id: str, body: StatusIn, db: DB, user: CurrentUser) -> IncidentDetail:
    return _detail(db, change_status(db, user, incident_id, body.expected, body.status, body.note), user)


@router.post("/incidents/{incident_id}/assignee", tags=["incidents"])
def set_assignee(incident_id: str, body: AssignIn, db: DB, user: CurrentUser) -> IncidentDetail:
    return _detail(db, assign(db, user, incident_id, body.assignee_id), user)


@router.get("/departments", tags=["departments"])
def departments(db: DB, user: CurrentUser) -> list[dict]:
    people = db.scalars(select(User).where(User.department_id.is_not(None)).order_by(User.name)).all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "categories": d.categories,
            "mine": d.id == user.department_id,
            "staff": [{"id": p.id, "name": p.name} for p in people if p.department_id == d.id]
            if user.role in ("staff", "admin")
            else [],
        }
        for d in db.scalars(select(Department).order_by(Department.name))
    ]


@router.get("/analytics/summary", tags=["analytics"])
def summary(db: DB) -> dict:
    """City-wide figures. Cached for a minute, since everyone sees the same numbers."""
    if cached := cache_get("analytics:summary"):
        return cached
    now, active = utcnow(), Incident.status.in_(ACTIVE)
    by_category = {c: {"active": 0, "resolved": 0} for c in CATEGORIES}
    for category, status, count in db.execute(
        select(Incident.category, Incident.status, func.count()).group_by(Incident.category, Incident.status)
    ):
        by_category[category]["active" if status in ACTIVE else "resolved"] += count
    overdue = db.scalar(
        select(func.count()).select_from(WorkOrder).join(Incident).where(active, WorkOrder.due_at < now)
    )
    spans = db.execute(
        select(Incident.created_at, Incident.resolved_at).where(
            Incident.resolved_at.is_not(None), Incident.resolved_at > now - timedelta(days=90)
        )
    ).all()
    hours = sorted((done - start).total_seconds() / 3600 for start, done in spans)
    weeks = []
    for back in range(7, -1, -1):
        start, end = now - timedelta(weeks=back + 1), now - timedelta(weeks=back)
        opened = db.scalar(
            select(func.count(Incident.id)).where(Incident.created_at > start, Incident.created_at <= end)
        )
        fixed = db.scalar(
            select(func.count(Incident.id)).where(Incident.resolved_at > start, Incident.resolved_at <= end)
        )
        weeks.append({"week_ending": end.date().isoformat(), "opened": opened, "fixed": fixed})
    result = {
        "active": sum(c["active"] for c in by_category.values()),
        "overdue": overdue,
        "median_hours_to_fix": round(hours[len(hours) // 2], 1) if hours else None,
        "reports": db.scalar(select(func.coalesce(func.sum(Incident.report_count), 0))),
        "by_category": [{"category": k, "label": CATEGORIES[k].label, **v} for k, v in by_category.items()],
        "weeks": weeks,
    }
    cache_set("analytics:summary", result, ttl=60)
    return result


@router.get("/analytics/hotspots", tags=["analytics"])
def hotspots(
    db: DB,
    days: Annotated[int, Query(ge=7, le=730)] = 180,
    radius_m: Annotated[int, Query(ge=30, le=1000)] = 150,
    min_incidents: Annotated[int, Query(ge=2, le=50)] = 3,
) -> list[dict]:
    """Places where separate faults keep appearing, which usually means a cause below the surface."""
    rows = db.scalars(
        select(Incident)
        .where(Incident.created_at > utcnow() - timedelta(days=days))
        .order_by(Incident.created_at.desc())
        .limit(5000)
    ).all()
    by_id = {r.id: r for r in rows}
    found = []
    for group in clusters([(r.id, r.lat, r.lon) for r in rows], radius_m, min_incidents)[:20]:
        members = [by_id[i] for i in group]
        counts: dict[str, int] = {}
        for m in members:
            counts[m.category] = counts.get(m.category, 0) + 1
        main = max(counts, key=counts.get)
        found.append(
            {
                "lat": round(sum(m.lat for m in members) / len(members), 6),
                "lon": round(sum(m.lon for m in members) / len(members), 6),
                "incidents": len(members),
                "active": sum(m.status in ACTIVE for m in members),
                "main_category": main,
                "main_share": round(counts[main] / len(members), 2),
                "last_at": max(m.created_at for m in members).isoformat(),
            }
        )
    return found
