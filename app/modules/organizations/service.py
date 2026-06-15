import secrets,string
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.organizations import repository
from slugify import slugify
from app.core.db import provisioning as db_provisioning
from app.core.db.tenant_db import get_tenant_db_session
from app.modules.organizations import tenant_repository
from app.core.db.tenant_db import get_tenant_engine
from app.core.db.base import TenantBase
from sqlalchemy import select, update
from app.modules.organizations.models import OrganizationJoinRequests
from datetime import datetime
from app.modules.auth.utils import extract_domain_parts, is_public_domain
from app.modules.auth.repository import get_user_by_id



#------------------------------------------Generate Org Code------------------------------------------------------------- 
async def generate_org_code(db:AsyncSession):
    characters=string.ascii_uppercase + string.digits
    
    for _ in range(5): # for _  : is used when you do not need the loop variable. # retry generating code 5 times
        random_part=''.join(secrets.choice(characters) for _ in range(5))# picks 1 character at a time then repeat 5 times → joins them → "X82PQ"
        org_code=f"ORG-{random_part}"
        existing=await repository.get_org_by_code(db,org_code)
        if not existing:
            return org_code
    raise HTTPException(status_code=500,detail="Could not generate unique org code. Try again.")
    
#------------------------------------------Generate tenant DB name----------------------------------------------------------
def generate_db_name(organization_name:str,org_id:int):
    clean_name=slugify(organization_name,separator="_")
    db_name=f"org_{clean_name}_{org_id}"
    return db_name


#-------------------------------------------Create Organization--------------------------------------------------------------
async def create_organization(db: AsyncSession, data, current_user_id: int):
    # Check if user already belongs to an org
    existing_member = await repository.check_existing_member(db, user_id=current_user_id)
    if existing_member:
        raise HTTPException(status_code=400, detail="You already belong to an organization.")

    # ── DOMAIN CHECK ──────────────────────────────────────────────────────────
    # Fetch the owner's email to extract domain/subdomain
    owner = await get_user_by_id(db, current_user_id)
    owner_domain, owner_subdomain = extract_domain_parts(owner.email)

    # If owner has a subdomain, check it is not already registered under another org.
    # Plain domain owners (no subdomain) skip this check — they just register the domain.
    # AFTER
    if not is_public_domain(owner.email):
        existing_domain = await repository.is_domain_registered(db, owner_domain)
        if existing_domain:
            raise HTTPException(
                status_code=400,
                detail=f"The domain '{owner_domain}' is already registered to another organization."
            )
    

    # 1. generate unique org_code
    org_code = await generate_org_code(db)

    # 2. create org in platform db with db_status="pending"
    org = await repository.create_org(
        db,
        organization_name=data.organization_name,
        organization_code=org_code,
        database_name="PENDING",
        owner_user_id=current_user_id,
    )

    # 3. generate tenant db name using org_id
    db_name = generate_db_name(data.organization_name, org.id)

    # 4. update org with real db_name
    org.database_name = db_name
    await db.flush()

    # 5. provision tenant db
    try:
        await db_provisioning.provision_child_db(db_name)
        tenant_engine = get_tenant_engine(db_name)
        async with tenant_engine.begin() as conn:
            await conn.run_sync(TenantBase.metadata.create_all)
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Organization creation failed: {str(e)}")

    # 6. update db_status to ready
    org.db_status = "READY"
    await db.flush()

    # 7. create member with role OWNER
    await repository.create_member(db, organization_id=org.id, user_id=current_user_id, role="OWNER")

    # ── DOMAIN REGISTRATION ───────────────────────────────────────────────────
    # Store the owner's domain + subdomain as the rule for this org.
    # subdomains is stored as a list so more can be appended later.
    # If owner had no subdomain (plain "acme.com"), subdomains is stored as None,
    # meaning: only plain-domain users can join (no subdomain restriction applies).
    if not is_public_domain(owner.email):
        await repository.create_org_domain(
            db,
            organization_id=org.id,
            domain=owner_domain,
            subdomains=[owner_subdomain] if owner_subdomain else [],
        )
    # ─────────────────────────────────────────────────────────────────────────

    # 8. commit everything
    await db.commit()
    await db.refresh(org)
    return org

#------------------------------------------------Join Organization---------------------------------------------------------------------
async def join_organization(db: AsyncSession, data, current_user_id: int):
    # 1. Find org by org_code
    org = await repository.get_org_by_code(db, data.organization_code)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found. Please check the org code.")

    # 2. Check if user is already a member
    existing_member = await repository.check_existing_member(db, user_id=current_user_id)
    if existing_member:
        raise HTTPException(status_code=400, detail="You are already a member of this organization.")

    # ── DOMAIN VALIDATION ────────────────────────────────────────────────────
    # Fetch the joining user's email
    joining_user = await get_user_by_id(db, current_user_id)
    user_domain, user_subdomain = extract_domain_parts(joining_user.email)

    # Fetch the org's domain rule
    domain_rule = await repository.get_org_domain(db, org.id)



    if domain_rule:
        # Base domain must match
        if user_domain != domain_rule.domain:
            raise HTTPException(
                status_code=403,
                detail=f"Your email domain '{user_domain}' is not allowed to join this organization.",
            )
        # Subdomain must be in allowed list (empty list = no restriction)
        allowed_subs = domain_rule.subdomains or []
        if allowed_subs and user_subdomain not in allowed_subs:
            allowed = ", ".join(allowed_subs)
            raise HTTPException(
                status_code=403,
                detail=f"Your subdomain '{user_subdomain}' is not allowed for this organization. "
                    f"Allowed: {allowed}.",
            )
    # If no domain_rule exists for this org, domain checking is skipped entirely.
    # This handles legacy orgs created before this feature was added.
    # ─────────────────────────────────────────────────────────────────────────

    # 3. Check if any existing request row exists for this user+org (any status)
    result = await db.execute(
        select(OrganizationJoinRequests).where(
            OrganizationJoinRequests.organization_id == org.id,
            OrganizationJoinRequests.user_id == current_user_id,
        )
    )
    existing_request = result.scalar_one_or_none()

    if existing_request:
        if existing_request.status == "PENDING":
            raise HTTPException(status_code=400, detail="You already have a pending request for this organization.")
        # Reuse the existing row — reset it back to PENDING
        existing_request.status = "PENDING"
        existing_request.requested_at = datetime.utcnow()
        existing_request.reviewed_at = None
        await db.flush()
        join_request = existing_request
    else:
        # 4. No prior record — create a fresh join request
        join_request = await repository.create_join_request(db, organization_id=org.id, user_id=current_user_id)

    # 5. commit & return
    await db.commit()
    await db.refresh(join_request)
    return join_request

 
#--------------------------------------------Deactivate Organization--------------------------------------------------------------------
async def deactivate_org(db: AsyncSession, org_id: int, current_user_id: int):
    org = await repository.get_org_by_id(db, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")
    if not org.is_active:
        raise HTTPException(status_code=400, detail="Organization is already deactivated")
    member = await repository.get_user_role(db, user_id=current_user_id, organization_id=org_id)
    if not member or member.role != "OWNER":
        raise HTTPException(status_code=403, detail="You are not authorized to delete this organization.")

    # Soft delete org
    await repository.soft_delete_org(db, org)

    # Mark all approved join requests as ORG_DELETED so members get correct redirect
    await db.execute(
        update(OrganizationJoinRequests)
        .where(
            OrganizationJoinRequests.organization_id == org_id,
            OrganizationJoinRequests.status == "APPROVED"
        )
        .values(status="ORG_DELETED")
    )

    await db.commit()
    return {"message": "Organization deactivated successfully."}


#-------------------------------------------Approve Request------------------------------------------------------------------------------
async def approve_request(db:AsyncSession,data,current_user_id:int):
    #1.fetch join request
    join_request=await repository.get_join_request(db,data.request_id)
    if not join_request:
        raise HTTPException(status_code=404,detail="Join request not found.")
    
    #2.check if request is still pending
    if join_request.status !="PENDING":
        raise HTTPException(status_code=400,detail=f"Request is already {join_request.status}")
    
    #3.check current user is OWNER
    member=await repository.get_user_role(
        db,
        user_id=current_user_id,
        organization_id=join_request.organization_id
    )
    if not member or member.role !="OWNER": 
        raise HTTPException(status_code=403,detail="You are not authorized to approve requests ")
    
    #4.update join requests status to APPROVED
    await repository.update_join_request_status(
        db,
        request_id=data.request_id,
        status="APPROVED"
    )
    #5.create member in org_members
    await repository.create_member(
        db,
        organization_id=join_request.organization_id,
        user_id=join_request.user_id,
        role="MEMBER"
    )

    #6.get tenant DB name
    org = await repository.get_org_by_id(db, join_request.organization_id)
    db_name = org.database_name
    if not db_name:
        raise HTTPException(status_code=404,detail="Tenant database not found.")
    
    #7. assign member to selected projects in tenant DB
    async for tenant_db in get_tenant_db_session(db_name):
        for project_id in data.project_ids:
            #check if already assigned
            existing=await tenant_repository.check_existing_project_member(
                tenant_db,
                project_id=project_id,
                user_id=join_request.user_id
            )

            if not existing:
                await tenant_repository.create_project_member(
                    tenant_db,
                    project_id=project_id,
                    user_id=join_request.user_id,
                    role="DEVELOPER"
                )
        await tenant_db.commit()

    #8.commit platform DB and return
    await db.commit()
    return{"message":"Request approved successfully.User is now a member."}

#---------------------------------------Reject Request--------------------------------------------------------------------------------------
async def reject_request(db:AsyncSession,data,current_user_id:int):
     #1.fetch join request
    join_request=await repository.get_join_request(db,data.request_id)
    if not join_request:
        raise HTTPException(status_code=404,detail="Join request not found.")
    
    #2.check if request is still pending
    if join_request.status !="PENDING":
        raise HTTPException(status_code=400,detail=f"Request is already {join_request.status}")
    
    #3.check current user is OWNER
    member=await repository.get_user_role(
        db,
        user_id=current_user_id,
        organization_id=join_request.organization_id   
    )
    if not member or member.role !="OWNER":
        raise HTTPException(status_code=403,detail="You are not authorized to reject requests ")
    
    #4.update join request status to REJECTED
    await repository.update_join_request_status(
        db,
        request_id=data.request_id,
        status="REJECTED"
    )

    #5.commit and return
    await db.commit()
    return{"message":"Request rejected successfully."}

# ---------------------------------------------------------
async def get_join_requests(db: AsyncSession, current_user_id: int):
    existing = await repository.check_existing_member(db, user_id=current_user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="No organization found.")
    return await repository.get_pending_requests(db, existing.organization_id)


async def remove_member(db: AsyncSession, organization_id: int, target_user_id: int, current_user_id: int):
    # 1. Only OWNER can remove
    member = await repository.get_user_role(db, user_id=current_user_id, organization_id=organization_id)
    if not member or member.role != "OWNER":
        raise HTTPException(status_code=403, detail="Only the owner can remove members.")

    # 2. Can't remove yourself
    if target_user_id == current_user_id:
        raise HTTPException(status_code=400, detail="You cannot remove yourself.")

    # 3. Can't remove another OWNER
    target = await repository.get_user_role(db, user_id=target_user_id, organization_id=organization_id)
    if not target:
        raise HTTPException(status_code=404, detail="Member not found.")
    if target.role == "OWNER":
        raise HTTPException(status_code=400, detail="Cannot remove another owner.")

    # 4. Remove from all project_members in tenant DB
    org = await repository.get_org_by_id(db, organization_id)
    try:
        async for tenant_db in get_tenant_db_session(org.database_name):
            await tenant_repository.remove_all_project_members(tenant_db, target_user_id)
            await tenant_db.commit()
    except Exception as e:
        # Log the error but don't block the member removal
        print(f"Warning: Could not remove tenant project memberships: {e}")
    # 5. Remove from org_members
    await repository.remove_member(db, organization_id, target_user_id)
    
    # 6. Update join request status to REMOVED
    await repository.update_member_join_request_status(db, organization_id, target_user_id, "REMOVED")
    
    await db.commit()
    return {"message": "Member removed successfully."}


async def purge_deleted_org(db: AsyncSession, current_user_id: int):
    
    org = await repository.get_inactive_org_by_owner(db, current_user_id)

    if not org:
        raise HTTPException(status_code=404, detail="No deleted organization found.")

    # 1. Drop the entire tenant database (all projects, sources, destinations, connections)
    if org.database_name and org.database_name != "PENDING":
        await db_provisioning.drop_tenant_db(org.database_name)

    # 2. Hard delete platform rows (members, join requests, org)
    await repository.hard_delete_org(db, org.id)
    await db.commit()

    return {"message": "Deleted organization permanently removed. You can now create a new one."}


async def reactivate_deleted_org(db: AsyncSession, current_user_id: int):
    org = await repository.get_inactive_org_by_owner(db, current_user_id)
    if not org:
        raise HTTPException(status_code=404, detail="No deleted organization found.")

    await repository.reactivate_org(db, org)
    await db.commit()
    return {"message": "Organization reactivated successfully."}



# ─── DOMAIN CONTROL ──────────────────────────────────────────────────────────

async def get_domain_rule(db: AsyncSession, organization_id: int, current_user_id: int):
    member = await repository.get_user_role(db, user_id=current_user_id, organization_id=organization_id)
    if not member or member.role != "OWNER":
        raise HTTPException(status_code=403, detail="Only the owner can view domain settings.")

    rule = await repository.get_org_domain(db, organization_id)
    if not rule:
        raise HTTPException(status_code=404, detail="No domain rule configured for this organization.")

    return rule


async def add_subdomain(db: AsyncSession, organization_id: int, subdomain: str, current_user_id: int):
    member = await repository.get_user_role(db, user_id=current_user_id, organization_id=organization_id)
    if not member or member.role != "OWNER":
        raise HTTPException(status_code=403, detail="Only the owner can modify domain settings.")

    rule = await repository.get_org_domain(db, organization_id)
    if not rule:
        raise HTTPException(status_code=404, detail="No domain rule configured for this organization.")

    subdomain = subdomain.strip().lower()
    if not subdomain:
        raise HTTPException(status_code=400, detail="Subdomain cannot be empty.")

    current = rule.subdomains or []
    if subdomain in current:
        raise HTTPException(status_code=400, detail=f"Subdomain '{subdomain}' is already in the allowed list.")

    try:
        updated = await repository.add_subdomain_to_org(db, organization_id, subdomain)
        await db.commit()
        return updated
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


async def remove_subdomain(db: AsyncSession, organization_id: int, subdomain: str, current_user_id: int):
    member = await repository.get_user_role(db, user_id=current_user_id, organization_id=organization_id)
    if not member or member.role != "OWNER":
        raise HTTPException(status_code=403, detail="Only the owner can modify domain settings.")

    subdomain = subdomain.strip().lower()

    try:
        updated = await repository.remove_subdomain_from_org(db, organization_id, subdomain)
        await db.commit()
        return updated
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))