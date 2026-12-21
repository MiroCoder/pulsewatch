from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, ForeignKey
from .database import Base
from sqlalchemy import DateTime, func
from datetime import datetime
from sqlalchemy import Boolean, true, Index, text

class Monitor(Base):
    __tablename__ = "monitors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable = False)
    url: Mapped[str] = mapped_column(String(2048), nullable = False)
    interval_seconds: Mapped[int] = mapped_column(nullable = False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable = False, server_default=true())
    checks : Mapped[list["CheckResult"]] = relationship(back_populates="monitor", cascade= "all, delete-orphan")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable = False, index= True)

class CheckResult(Base):
    __tablename__ = "check_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id : Mapped[int] = mapped_column(ForeignKey("monitors.id"))
    status_code: Mapped[int | None] = mapped_column(nullable = True)
    latency_ms: Mapped[float | None] = mapped_column(nullable=True)
    error: Mapped[str | None] = mapped_column(String, nullable = True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    monitor: Mapped["Monitor"] = relationship(back_populates="checks")

class Incident(Base):
    __tablename__ = "incidents"

    __table_args__ = (
        Index(
            "uq_open_incident_per_monitor",
            "monitor_id",
            unique=True,
            postgresql_where=text("resolved_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", name="incidents_monitor_id_fkey", ondelete="CASCADE")
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default = func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable = True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable = True)

class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE")
    )
    event: Mapped[str] = mapped_column(String(50))
    reason: Mapped[str | None] = mapped_column(String(200), nullable = True)
    status: Mapped[str] = mapped_column(String(20), server_default="PENDING")
    attempts: Mapped[int] = mapped_column(server_default="0")
    error: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable = True)

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key= True)
    email: Mapped[str] = mapped_column(String(254), unique = True, nullable=False)
    password_hash: Mapped[str]= mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(nullable = False, server_default=true())
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default = func.now())