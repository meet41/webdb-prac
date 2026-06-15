from sqlalchemy.orm import Mapped, mapped_column,relationship
from sqlalchemy import String, BIGINT, TIMESTAMP, ForeignKey,Boolean, JSON
from sqlalchemy.sql import func
from datetime import datetime
from typing import Optional
from app.core.db.base import TenantBase

class Connection(TenantBase):
    __tablename__="connections"

    id:Mapped[int]=mapped_column(BIGINT,primary_key=True,autoincrement=True,nullable=False)
    project_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("projects.id"),nullable=False) 
    connection_name:Mapped[str]=mapped_column(String(150),nullable=False)
    source_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("sources.id"),nullable=False)
    destination_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("destinations.id"),nullable=False)
    is_active:Mapped[bool]=mapped_column(Boolean,server_default="1",nullable=False)
    created_by:Mapped[int]=mapped_column(BIGINT,nullable=False)
    created_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now())
    updated_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now(),onupdate=func.now())
    rules: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, server_default=None)

    source = relationship("Source", back_populates="connections")
    destination = relationship("Destination", back_populates="connections")
