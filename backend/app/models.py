from datetime import datetime

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, UTCDateTime, new_id, utcnow


class Row:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Department(Row, Base):
    __tablename__ = "departments"
    name: Mapped[str] = mapped_column(String(120), unique=True)
    categories: Mapped[list] = mapped_column(JSONType, default=list)


class User(Row, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="citizen")  # citizen, staff, admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))


class Place(Row, Base):
    """Somewhere that makes a nearby fault more urgent, such as a school or a hospital."""

    __tablename__ = "places"
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(30))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)


class Incident(Row, Base):
    """One real-world fault, however many people report it."""

    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_lat_lon", "lat", "lon"),
        Index("ix_incidents_status_priority", "status", "priority"),
    )
    category: Mapped[str] = mapped_column(String(30), index=True)
    status: Mapped[str] = mapped_column(String(20), default="open")
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    embedding: Mapped[list | None] = mapped_column(JSONType, deferred=True)  # mean of its reports
    embedding_model: Mapped[str] = mapped_column(String(40), default="")
    report_count: Mapped[int] = mapped_column(Integer, default=0)
    reporter_count: Mapped[int] = mapped_column(Integer, default=0)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    priority_factors: Mapped[list] = mapped_column(JSONType, default=list)
    last_reported_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    reports: Mapped[list["Report"]] = relationship(order_by="Report.created_at", viewonly=True)
    events: Mapped[list["IncidentEvent"]] = relationship(order_by="IncidentEvent.seq", viewonly=True)
    work_order: Mapped["WorkOrder | None"] = relationship(viewonly=True)


class Report(Row, Base):
    """What one person sent. Never edited after processing, so a wrong merge can be traced."""

    __tablename__ = "reports"
    __table_args__ = (Index("ix_reports_status_created", "status", "created_at"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    incident_id: Mapped[str | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued, linked, review, rejected
    image_key: Mapped[str] = mapped_column(String(80))
    note: Mapped[str] = mapped_column(Text, default="")
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    chosen_category: Mapped[str | None] = mapped_column(String(30))
    predicted_category: Mapped[str | None] = mapped_column(String(30))
    confidence: Mapped[float | None] = mapped_column(Float)
    embedding: Mapped[list | None] = mapped_column(JSONType, deferred=True)
    embedding_model: Mapped[str] = mapped_column(String(40), default="")
    match: Mapped[dict | None] = mapped_column(JSONType)  # why it joined its incident


class WorkOrder(Row, Base):
    __tablename__ = "work_orders"
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), unique=True)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"), index=True)
    assignee_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    due_at: Mapped[datetime] = mapped_column(UTCDateTime)
    department: Mapped[Department] = relationship()
    assignee: Mapped[User | None] = relationship()


class IncidentEvent(Row, Base):
    """Append-only audit trail. The application never updates or deletes these rows."""

    __tablename__ = "incident_events"
    __table_args__ = (UniqueConstraint("incident_id", "seq"),)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20))  # created, report, status, assigned
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    detail: Mapped[dict] = mapped_column(JSONType, default=dict)


class Notification(Row, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    message: Mapped[str] = mapped_column(String(300))
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
