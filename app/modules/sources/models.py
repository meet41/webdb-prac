from sqlalchemy.orm import Mapped, mapped_column,relationship
from sqlalchemy import String, BIGINT, TIMESTAMP, ForeignKey, TEXT, Boolean, JSON
from sqlalchemy.sql import func
from datetime import datetime
from typing import Optional
from app.core.db.base import TenantBase

class Source(TenantBase):
    __tablename__="sources"

    id:Mapped[int]=mapped_column(BIGINT,primary_key=True,nullable=False,autoincrement=True)
    project_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("projects.id"),nullable=False)
    source_name:Mapped[str]=mapped_column(String(150),nullable=False)
    source_token:Mapped[str]=mapped_column(String(64),unique=True,nullable=False)
    description:Mapped[Optional[str]]=mapped_column(TEXT,nullable=True)
    auth_type:Mapped[str]=mapped_column(String(50),nullable=False,server_default="none")
    auth_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_active:Mapped[bool]=mapped_column(Boolean,server_default="1",nullable=False)
    created_by:Mapped[int]=mapped_column(BIGINT,nullable=False)
    created_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now())
    updated_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now(),onupdate=func.now())
    event_id_path: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    
    connections=relationship("Connection",back_populates="source")
