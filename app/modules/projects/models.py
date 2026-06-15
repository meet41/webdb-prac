from sqlalchemy import String, BIGINT, func, UniqueConstraint, Boolean, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column,relationship
from sqlalchemy import ForeignKey
from app.core.db.base import TenantBase
from datetime import datetime

class Projects(TenantBase):
    __tablename__="projects"

    id:Mapped[int]=mapped_column(BIGINT,primary_key=True,nullable=False,autoincrement=True)
    project_name:Mapped[str]=mapped_column(String(150),nullable=False)
    organization_id:Mapped[int]=mapped_column(BIGINT,nullable=False)
    created_by:Mapped[int]=mapped_column(BIGINT,nullable=False)
    created_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now())
    updated_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now(),onupdate=func.now())
    is_active : Mapped[bool] = mapped_column(Boolean, default=True)
    deleted_at: Mapped[datetime | None] = mapped_column(nullable=True)

    destination=relationship("Destination",back_populates="project") # Relationship #back_populates uses the attribute name of the destination table 


class ProjectMembers(TenantBase):
    __tablename__="project_members"

    __table_args__=(UniqueConstraint("project_id","user_id",name="unique_project_members"),)

    id:Mapped[int]=mapped_column(BIGINT,primary_key=True,nullable=False,autoincrement=True)
    project_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("projects.id"),nullable=False)
    user_id:Mapped[int]=mapped_column(BIGINT,nullable=False)
    role:Mapped[str]=mapped_column(String(50),nullable=False)
    created_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now())
    updated_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now(),onupdate=func.now())


