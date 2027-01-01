from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

CategoryName = Literal["manhole", "water_leak", "pothole", "streetlight", "garbage"]
Status = Literal["open", "acknowledged", "in_progress", "resolved", "closed"]
Note = Annotated[str, Field(max_length=1000)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ReportOut(Out):
    id: str
    status: str
    incident_id: str | None
    image_key: str
    note: str
    lat: float
    lon: float
    chosen_category: str | None
    predicted_category: str | None
    confidence: float | None
    match: dict | None
    created_at: datetime


class IncidentRow(Out):
    id: str
    category: str
    status: str
    lat: float
    lon: float
    priority: int
    report_count: int
    created_at: datetime
    last_reported_at: datetime


class WorkOrderOut(BaseModel):
    department: str
    department_id: str
    assignee: str | None
    due_at: datetime


class EventOut(BaseModel):
    seq: int
    kind: str
    actor: str | None
    detail: dict
    created_at: datetime


class PhotoOut(BaseModel):
    """A report as the public sees it: no name, no exact position."""

    image_key: str
    note: str
    match: dict | None
    created_at: datetime


class IncidentDetail(IncidentRow):
    reporter_count: int
    priority_factors: list[dict]
    resolved_at: datetime | None
    work_order: WorkOrderOut | None
    photos: list[PhotoOut]
    events: list[EventOut]
    can_manage: bool
    can_reopen: bool


class StatusIn(BaseModel):
    expected: Status
    status: Status
    note: Note = ""


class AssignIn(BaseModel):
    assignee_id: str | None


class ReviewIn(BaseModel):
    """A category files the report, null rejects it."""

    category: CategoryName | None


class NotificationOut(Out):
    id: str
    incident_id: str
    message: str
    created_at: datetime
    read_at: datetime | None
