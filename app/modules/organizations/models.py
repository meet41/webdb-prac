from app.core.db.base import Base
from sqlalchemy.orm import Mapped,mapped_column
from sqlalchemy import String,BIGINT,TIMESTAMP,ForeignKey,UniqueConstraint,Boolean
from sqlalchemy.sql import func
from datetime import datetime
from typing import Optional
from sqlalchemy import JSON



class Organizations(Base):
    __tablename__="organizations" # Name of the table in the database

    id: Mapped[int]=mapped_column(BIGINT,primary_key=True,autoincrement=True)
    organization_name:Mapped[str]= mapped_column(String(150),nullable=False)
    organization_code:Mapped[str] = mapped_column(String(25),unique=True,nullable=False)
    database_name:Mapped[str] = mapped_column(String(150),unique=True,nullable=False)
    owner_user_id:Mapped[int] = mapped_column(BIGINT,ForeignKey("users.id"),nullable=False)
    db_status:Mapped[str]= mapped_column(String(20),server_default="PENDING",nullable=False)
    is_active:Mapped[bool]=mapped_column(Boolean,server_default="1",nullable=False)
    deactivated_at: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)
    created_at:Mapped[datetime]= mapped_column(TIMESTAMP,server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP, server_default=func.now(), onupdate=func.now())

class OrganizationMembers(Base):
    __tablename__="organization_members"

    __table_args__=(UniqueConstraint("organization_id","user_id",name="unique_org_member"),
                    UniqueConstraint("user_id",name="unique_user_org")) #, using this so that it consider it as a tuple not parentheses

    id:Mapped[int]=mapped_column(BIGINT,primary_key=True,autoincrement=True)
    organization_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("organizations.id"),nullable=False)
    user_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("users.id"),nullable=False)
    role:Mapped[str]=mapped_column(String(50),nullable=False)
    created_at:Mapped[datetime] = mapped_column(TIMESTAMP,server_default=func.now())

class OrganizationJoinRequests(Base):
    __tablename__="organization_join_requests"

    # __table_args__=(UniqueConstraint("organization_id","user_id",name="unique_join_request"),)

    id:Mapped[int]=mapped_column(BIGINT,primary_key=True,autoincrement=True)
    organization_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("organizations.id"),nullable=False)
    user_id:Mapped[int]=mapped_column(BIGINT,ForeignKey("users.id"),nullable=False)
    status:Mapped[str]=mapped_column(String(30),server_default="PENDING",nullable=False)
    requested_at:Mapped[datetime]=mapped_column(TIMESTAMP,server_default=func.now())
    reviewed_at:Mapped[Optional[datetime]]=mapped_column(TIMESTAMP,nullable=True)

    
class OrganizationDomains(Base):
    __tablename__ = "organization_domains"

    __table_args__ = (
        # One domain entry per org
        UniqueConstraint("organization_id", name="unique_org_domain"),
        UniqueConstraint("domain", name="unique_domain_global"),)

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(BIGINT, ForeignKey("organizations.id"), nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    subdomains: Mapped[Optional[list]] = mapped_column(JSON, nullable=True, default=list)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, server_default=func.now())