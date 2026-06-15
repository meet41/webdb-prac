from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,delete, func
from sqlalchemy.orm.attributes import flag_modified
from datetime import datetime
from app.modules.organizations.models import Organizations, OrganizationMembers, OrganizationJoinRequests, OrganizationDomains
from app.modules.auth.models import Users


#-------------------------------------------ORGANIZATIONS-----------------------------------------

async def get_org_by_code(db:AsyncSession,org_code:str):
    result=await db.execute(select(Organizations).where(Organizations.organization_code == org_code, Organizations.is_active == True))

    return result.scalar_one_or_none() #Model object — use org.organization_name directly

async def get_org_by_id(db:AsyncSession,org_id:int):
    result = await db.execute(select(Organizations).where(
    Organizations.id == org_id,
    Organizations.is_active == True
))
    return result.scalar_one_or_none() # optimized for primary key lookup

async def create_org(db:AsyncSession,organization_name:str,organization_code:str,database_name:str,owner_user_id:int):
    org=Organizations(organization_name=organization_name,organization_code=organization_code,database_name=database_name,owner_user_id=owner_user_id)
    db.add(org)
    await db.flush()#flush saves temporarily. (Send pending sql to db without commit)
    return org

async def soft_delete_org(db:AsyncSession,org:Organizations):
    org.is_active=False
    org.deactivated_at=datetime.utcnow()
    await db.flush()
    return org 
    

async def hard_delete_org(db:AsyncSession,org_id:int):
    #delete org_members first
    await db.execute(delete(OrganizationMembers).where(OrganizationMembers.organization_id==org_id))
    #delete org_join_requests
    await db.execute(delete(OrganizationJoinRequests).where(OrganizationJoinRequests.organization_id==org_id))
    #delete org itself
    await db.execute(delete(Organizations).where(Organizations.id==org_id))
    await db.flush()

#-------------------------------------ORGANIZATION MEMBERS------------------------------------------------------------------------

async def create_member(db:AsyncSession,organization_id:int,user_id:int,role:str):
    org_member=OrganizationMembers(organization_id=organization_id,user_id=user_id,role=role)
    db.add(org_member)
    await db.flush()
    return org_member

async def check_existing_member(db:AsyncSession,user_id:int):
    result=await db.execute(select(OrganizationMembers)
.join(Organizations, OrganizationMembers.organization_id == Organizations.id)
.where(OrganizationMembers.user_id == user_id, Organizations.is_active == True))
    return result.scalar_one_or_none()

async def get_user_role(db:AsyncSession,user_id:int,organization_id:int):
    result=await db.execute(select(OrganizationMembers)
.join(Organizations, OrganizationMembers.organization_id == Organizations.id)
.where(
    OrganizationMembers.user_id == user_id,
    OrganizationMembers.organization_id == organization_id,
    Organizations.is_active == True
))
    return result.scalar_one_or_none()

#----------------------------------------ORGANIZATION JOIN REQUESTS-----------------------------------------------------------------

async def check_pending_request(db:AsyncSession,organization_id:int,user_id:int):
    result=await db.execute(select(OrganizationJoinRequests).where(OrganizationJoinRequests.organization_id==organization_id,OrganizationJoinRequests.user_id==user_id,OrganizationJoinRequests.status=="PENDING"))
    return result.scalar_one_or_none()

async def create_join_request(db:AsyncSession,organization_id:int,user_id:int):
    org_join_request=OrganizationJoinRequests(organization_id=organization_id,user_id=user_id)
    db.add(org_join_request)
    await db.flush()
    return org_join_request

async def update_join_request_status(db:AsyncSession,request_id:int,status:str):
    result=await db.execute(select(OrganizationJoinRequests).where(OrganizationJoinRequests.id==request_id))
    join_request=result.scalar_one_or_none()

    if join_request:
        join_request.status=status
        join_request.reviewed_at=datetime.utcnow()
        await db.flush()
        return join_request


async def update_member_join_request_status(db: AsyncSession, organization_id: int, user_id: int, status: str):
    result = await db.execute(
        select(OrganizationJoinRequests).where(
            OrganizationJoinRequests.organization_id == organization_id,
            OrganizationJoinRequests.user_id == user_id,
            OrganizationJoinRequests.status == "APPROVED"
        )
    )
    join_request = result.scalar_one_or_none()

    if join_request:
        join_request.status = status
        join_request.reviewed_at = datetime.utcnow()
        await db.flush()
        return join_request

async def get_join_request(db:AsyncSession,request_id:int):
    return await db.get(OrganizationJoinRequests,request_id)

#--------------------------------------ORGANIZATION DB ACCESS---------------------------------------------------------------------------

# Get database_name of org that current user belongs to 
async def get_user_org_db_name(db:AsyncSession,user_id:int):
    result=await db.execute(select(Organizations.database_name)
                            .join(OrganizationMembers,Organizations.id==OrganizationMembers.organization_id)
                            .where(OrganizationMembers.user_id==user_id)
                            )
    return result.scalar_one_or_none()  #Returns single value directly Example → "org_my_company_1" Or None if user has no org

#-------------------------------------------------------------------------------------
async def get_pending_requests(db: AsyncSession, organization_id: int):
    query = (
        select(
            OrganizationJoinRequests.id,
            OrganizationJoinRequests.organization_id,
            OrganizationJoinRequests.user_id,
            OrganizationJoinRequests.status,
            OrganizationJoinRequests.requested_at,
            Users.name
        )
        .join(Users, OrganizationJoinRequests.user_id == Users.id)
        .where(
            OrganizationJoinRequests.organization_id == organization_id,
            OrganizationJoinRequests.status == "PENDING"
        )
    )
    result = await db.execute(query)
    return result.mappings().all()

async def get_all_org_members(db: AsyncSession, organization_id: int):
    result = await db.execute(
        select(
            OrganizationMembers.user_id,
            OrganizationMembers.role,
            Users.name,
            Users.email,
        )
        .join(Users, OrganizationMembers.user_id == Users.id)
        .join(Organizations, OrganizationMembers.organization_id == Organizations.id)
        .where(
            OrganizationMembers.organization_id == organization_id,
            Organizations.is_active == True
        )
    )
    return result.mappings().all()

async def remove_member(db: AsyncSession, organization_id: int, user_id: int):
    await db.execute(
        delete(OrganizationMembers).where(
            OrganizationMembers.organization_id == organization_id,
            OrganizationMembers.user_id == user_id
        )
    )
    await db.flush()


async def reactivate_org(db: AsyncSession, org: Organizations):
    org.is_active = True
    org.deactivated_at = None
    await db.flush()
    return org



async def get_pending_request_by_user(db: AsyncSession, user_id: int):
    """Returns the first PENDING join request for a user (any org)."""
    result = await db.execute(
        select(OrganizationJoinRequests).where(
            OrganizationJoinRequests.user_id == user_id,
            OrganizationJoinRequests.status == "PENDING"
        )
    )
    return result.scalar_one_or_none()


async def get_removed_or_deleted_request(db: AsyncSession, user_id: int):
    """Returns the most recent REMOVED/ORG_DELETED join request row for a user, with org name."""
    result = await db.execute(
        select(OrganizationJoinRequests, Organizations.organization_name)
        .join(Organizations, OrganizationJoinRequests.organization_id == Organizations.id)
        .where(
            OrganizationJoinRequests.user_id == user_id,
            OrganizationJoinRequests.status.in_(["REMOVED", "ORG_DELETED"])
        )
        .order_by(OrganizationJoinRequests.reviewed_at.desc())
    )
    return result.first()  # returns (OrganizationJoinRequests, org_name) or None


async def count_pending_join_requests(db: AsyncSession, organization_id: int) -> int:
    """Returns count of PENDING join requests for an org using a COUNT query."""
    result = await db.execute(
        select(func.count()).select_from(OrganizationJoinRequests).where(
            OrganizationJoinRequests.organization_id == organization_id,
            OrganizationJoinRequests.status == "PENDING"
        )
    )
    return result.scalar()


async def get_inactive_org_by_owner(db: AsyncSession, user_id: int):
    """Returns a soft-deleted (is_active=False) org owned by the given user."""
    result = await db.execute(
        select(Organizations).where(
            Organizations.owner_user_id == user_id,
            Organizations.is_active == False
        )
    )
    return result.scalar_one_or_none()


# ─── DOMAIN MAPPING ──────────────────────────────────────────────────────────

async def create_org_domain(db: AsyncSession, organization_id: int, domain: str, subdomains: list[str]):
    entry = OrganizationDomains(
        organization_id=organization_id,
        domain=domain,
        subdomains=subdomains,
    )
    db.add(entry)
    await db.flush()
    return entry


async def get_org_domain(db: AsyncSession, organization_id: int):
    result = await db.execute(
        select(OrganizationDomains).where(
            OrganizationDomains.organization_id == organization_id
        )
    )
    return result.scalar_one_or_none()


async def is_domain_registered(db: AsyncSession, domain: str):
    result = await db.execute(
        select(OrganizationDomains).where(
            OrganizationDomains.domain == domain
        )
    )
    return result.scalar_one_or_none()

from sqlalchemy.orm.attributes import flag_modified

async def add_subdomain_to_org(db: AsyncSession, organization_id: int, subdomain: str):
    entry = await get_org_domain(db, organization_id)
    if not entry:
        raise ValueError("No domain rule found for this organization.")

    current = list(entry.subdomains or [])  # copy, don't mutate the original
    if subdomain not in current:
        current.append(subdomain)
        entry.subdomains = current
        flag_modified(entry, "subdomains")  # tell SQLAlchemy this JSON field changed
        await db.flush()
    return entry


async def remove_subdomain_from_org(db: AsyncSession, organization_id: int, subdomain: str):
    entry = await get_org_domain(db, organization_id)
    if not entry:
        raise ValueError("No domain rule found for this organization.")

    current = list(entry.subdomains or [])  # copy, don't mutate the original

    if subdomain not in current:
        raise ValueError(f"Subdomain '{subdomain}' is not in the list.")

    if len(current) == 1:
        raise ValueError(
            "Cannot remove the last subdomain. At least one must remain."
        )

    current.remove(subdomain)
    entry.subdomains = current
    flag_modified(entry, "subdomains")  # tell SQLAlchemy this JSON field changed
    await db.flush()
    return entry