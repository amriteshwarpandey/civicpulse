import logging

from sqlalchemy import select

from app.categories import CATEGORIES
from app.config import settings
from app.core.db import SessionLocal, session_scope
from app.core.realtime import hub
from app.core.tasks import celery_app
from app.incidents import ACTIVE, file_report, issue_work_order, reprioritise
from app.models import Incident, Report
from app.storage import get_store
from app.vision.analyser import get_analyser

log = logging.getLogger(__name__)
celery_app.conf.beat_schedule = {"refresh-priorities": {"task": "refresh_priorities", "schedule": 3600}}


@celery_app.task(name="process_report", autoretry_for=(OSError,), retry_backoff=True, max_retries=5)
def process_report(report_id: str) -> None:
    """Classify the photo, then file it. Safe to deliver twice: only a queued report is processed."""
    with session_scope() as db:
        report = db.get(Report, report_id)
        if report is None or report.status != "queued":
            return
        key, chosen = report.image_key, report.chosen_category
    analysis = get_analyser().analyse(get_store().get(key))  # slow, so no transaction is open

    with session_scope() as db:
        report = db.scalar(select(Report).where(Report.id == report_id).with_for_update())
        if report.status != "queued":
            return
        report.embedding, report.embedding_model = analysis.embedding, analysis.model
        report.predicted_category, report.confidence = analysis.category, analysis.confidence
        category = decide(chosen, analysis.category, analysis.confidence)
        if category is None:
            report.status = "review"
        user_id = report.user_id
    if category is None:
        hub.publish(f"user:{user_id}", {"type": "report", "id": report_id, "status": "review"})
        return
    # A new session, because file_report commits while it still holds its area lock.
    with SessionLocal() as db:
        file_report(db, db.get(Report, report_id), category)


def decide(chosen: str | None, predicted: str | None, confidence: float) -> str | None:
    """The reporter was there, so their choice wins unless the photo is clearly something else."""
    sure = confidence >= settings.min_confidence
    if chosen in CATEGORIES:
        contradicted = confidence >= 0.9 and predicted != chosen
        return None if contradicted else chosen
    return predicted if sure and predicted in CATEGORIES else None


@celery_app.task(name="refresh_priorities")
def refresh_priorities() -> int:
    """Waiting time is part of the priority, so open incidents are rescored every hour."""
    with session_scope() as db:
        ids = db.scalars(select(Incident.id).where(Incident.status.in_(ACTIVE))).all()
    for incident_id in ids:
        with session_scope() as db:
            incident = db.scalar(select(Incident).where(Incident.id == incident_id).with_for_update())
            if incident and incident.status in ACTIVE:
                reprioritise(db, incident)
                issue_work_order(db, incident)
    return len(ids)
