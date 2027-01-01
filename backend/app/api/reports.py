from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, WebSocket
from sqlalchemy import select

from app.categories import CATEGORIES
from app.config import settings
from app.core.cache import rate_limit
from app.core.db import new_id, utcnow
from app.core.errors import Conflict, Forbidden, NotFound, Unprocessable
from app.core.realtime import hub
from app.core.security import DB, CurrentUser, websocket_user
from app.core.tasks import enqueue
from app.incidents import file_report
from app.models import Notification, Report
from app.schemas import CategoryName, NotificationOut, ReportOut, ReviewIn
from app.storage import get_store
from app.tasks import process_report
from app.vision.analyser import get_analyser
from app.vision.images import clean_photo

router = APIRouter()


@router.get("/categories", tags=["reports"])
def categories() -> dict:
    """`automatic` tells the form whether the reporter may leave the category out."""
    return {
        "automatic": get_analyser().classifies,
        "categories": [{"id": key, "label": c.label} for key, c in CATEGORIES.items()],
    }


@router.post("/reports", status_code=202, tags=["reports"])
def send_report(
    db: DB,
    user: CurrentUser,
    photo: Annotated[UploadFile, File()],
    lat: Annotated[float | None, Form(ge=-90, le=90)] = None,
    lon: Annotated[float | None, Form(ge=-180, le=180)] = None,
    note: Annotated[str, Form(max_length=1000)] = "",
    category: Annotated[CategoryName | None, Form()] = None,
) -> ReportOut:
    """Accept a photo and process it in the background. Uses the photo's own GPS if none is given."""
    rate_limit(f"reports:{user.id}", settings.reports_per_hour, window=3600)
    data = photo.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise Unprocessable("The photo is larger than 12 MB.")
    jpeg, gps = clean_photo(data)
    if lat is None or lon is None:
        if gps is None:
            raise Unprocessable("The photo has no location. Mark the place on the map.", code="no_location")
        lat, lon = gps
    if category is None and not get_analyser().classifies:
        raise Unprocessable("Choose what is broken.", code="category_needed")
    key = f"{new_id()}.jpg"
    get_store().put(key, jpeg)
    report = Report(user_id=user.id, image_key=key, note=note, lat=lat, lon=lon, chosen_category=category)
    db.add(report)
    db.commit()
    enqueue(process_report, report.id)
    db.refresh(report)
    return report


@router.get("/reports/mine", tags=["reports"])
def my_reports(db: DB, user: CurrentUser) -> list[ReportOut]:
    return db.scalars(
        select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc()).limit(100)
    ).all()


@router.get("/reports/review", tags=["review"])
def review_queue(db: DB, user: CurrentUser) -> list[ReportOut]:
    """Photos the model could not place, oldest first."""
    _staff(user)
    return db.scalars(
        select(Report).where(Report.status == "review").order_by(Report.created_at).limit(100)
    ).all()


@router.post("/reports/{report_id}/review", tags=["review"])
def review(report_id: str, body: ReviewIn, db: DB, user: CurrentUser) -> ReportOut:
    _staff(user)
    report = db.scalar(select(Report).where(Report.id == report_id).with_for_update())
    if report is None:
        raise NotFound("Report not found.")
    if report.status != "review":
        raise Conflict("Someone else already reviewed this report.")
    if body.category is None:
        report.status = "rejected"
        db.commit()
        hub.publish(f"user:{report.user_id}", {"type": "report", "id": report.id, "status": "rejected"})
    else:
        db.commit()  # let go of the row before waiting for the area lock
        file_report(db, report, body.category)
    db.refresh(report)
    return report


def _staff(user) -> None:
    if user.role not in ("staff", "admin"):
        raise Forbidden("Only staff can review reports.")


@router.get("/media/{key}", tags=["reports"])
def photo(key: str) -> Response:
    """Photos are public, like the map. Their names cannot be guessed and carry no metadata."""
    return Response(
        get_store().get(key),
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.get("/notifications", tags=["notifications"])
def notifications(
    db: DB, user: CurrentUser, limit: Annotated[int, Query(ge=1, le=100)] = 30
) -> list[NotificationOut]:
    return db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    ).all()


@router.post("/notifications/read", status_code=204, tags=["notifications"])
def mark_read(db: DB, user: CurrentUser) -> None:
    for item in db.scalars(
        select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    ):
        item.read_at = utcnow()
    db.commit()


@router.websocket("/ws")
async def live(ws: WebSocket) -> None:
    """Map updates for everyone, personal updates for signed-in people."""
    user = websocket_user(ws)
    origin = ws.headers.get("origin")
    if origin and origin not in settings.allowed_origins:
        await ws.close(code=4403)
        return
    await hub.serve(ws, ["incidents", *([f"user:{user.id}"] if user else [])])
