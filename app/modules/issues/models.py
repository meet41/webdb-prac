from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, BIGINT, TIMESTAMP, Boolean, JSON, TEXT, Integer
from sqlalchemy.sql import func
from datetime import datetime
from typing import Optional
from app.core.db.base import TenantBase


class Issue(TenantBase):
    __tablename__ = "issues"

    id:               Mapped[int]           = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    project_id:       Mapped[int]           = mapped_column(BIGINT, nullable=False, index=True)
    source_id:        Mapped[int]           = mapped_column(BIGINT, nullable=False)
    connection_id:    Mapped[Optional[int]] = mapped_column(BIGINT, nullable=True, index=True)
    destination_id:   Mapped[Optional[int]] = mapped_column(BIGINT, nullable=True)
    event_id:         Mapped[str]           = mapped_column(String(64), nullable=False)   # MongoDB event_id
    issue_type:       Mapped[str]           = mapped_column(String(50), nullable=False)   # delivery_failure | filtered | destination_error | no_connections
    status:           Mapped[str]           = mapped_column(String(30), server_default="open", nullable=False, index=True)
    error_message:    Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    response_status:  Mapped[Optional[int]] = mapped_column(Integer, nullable=True)       # HTTP code, 0 = timeout/network
    destination_url:  Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    connection_name:  Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    occurrence_count: Mapped[int]           = mapped_column(Integer, server_default="1", nullable=False)
    first_occurred_at: Mapped[datetime]     = mapped_column(TIMESTAMP, server_default=func.now())
    last_occurred_at:  Mapped[datetime]     = mapped_column(TIMESTAMP, server_default=func.now(), onupdate=func.now())
    acknowledged_at:   Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)
    resolved_at:       Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)
    closed_at:         Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)


class IssueTrigger(TenantBase):
    __tablename__ = "issue_triggers"

    id:               Mapped[int]           = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    project_id:       Mapped[int]           = mapped_column(BIGINT, nullable=False, index=True)
    trigger_name:     Mapped[str]           = mapped_column(String(150), nullable=False)
    connection_scope: Mapped[str]           = mapped_column(String(20), nullable=False, server_default="all")  # "all" | "specific"
    connection_id:    Mapped[Optional[int]] = mapped_column(BIGINT, nullable=True)                             # NULL when scope=all
    trigger_on:       Mapped[dict]          = mapped_column(JSON, nullable=False)                              # list: ["delivery_failure","filtered"]
    is_enabled:       Mapped[bool]          = mapped_column(Boolean, server_default="1", nullable=False)
    send_email:       Mapped[bool]          = mapped_column(Boolean, server_default="1", nullable=False)
    created_by:       Mapped[int]           = mapped_column(BIGINT, nullable=False)
    created_at:       Mapped[datetime]      = mapped_column(TIMESTAMP, server_default=func.now())
    updated_at:       Mapped[datetime]      = mapped_column(TIMESTAMP, server_default=func.now(), onupdate=func.now())