from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.issues import repository
from app.modules.issues.schemas import CreateTrigger, UpdateTrigger


# ─────────────────────────── ISSUE CREATION (called from delivery) ────────────

async def create_issue_if_triggered(
    db: AsyncSession,
    project_id:     int,
    issue_type:     str,
    error_message:  str,
    response_status: int | None,
    event_id:       str,
    source_id:      int,
    org_id:         int,
    database_name:  str,
    connection_id:  int | None = None,
    destination_id: int | None = None,
    destination_url: str | None = None,
    connection_name: str | None = None,
) -> None:
    """
    Always creates or increments an issue when a delivery failure, filter, or
    no-connections event occurs. Triggers only decide whether to send an
    email — they no longer gate issue creation.

    `connection_id`/`destination_id`/`destination_url`/`connection_name` are
    None for source-level issues (currently just `no_connections`), where
    there is no specific connection/destination to attach to.
    """

    # ── 1. Check for an existing open/acknowledged issue ──────────────────────
    if connection_id is None:
        existing = await repository.get_open_issue_for_source(db, project_id, source_id, issue_type)
    else:
        existing = await repository.get_open_issue_for_connection(db, project_id, connection_id, issue_type)

    if existing:
        await repository.increment_issue(db, existing)
        await db.commit()
        return  # already exists — no email for repeated occurrences

    # ── 2. Always create a new issue ──────────────────────────────────────────
    issue = await repository.create_issue(
        db,
        project_id=project_id,
        source_id=source_id,
        connection_id=connection_id,
        destination_id=destination_id,
        event_id=event_id,
        issue_type=issue_type,
        status="open",
        error_message=error_message,
        response_status=response_status,
        destination_url=destination_url,
        connection_name=connection_name,
        occurrence_count=1,
        first_occurred_at=datetime.now(timezone.utc),
        last_occurred_at=datetime.now(timezone.utc),
    )
    await db.commit()
    await db.refresh(issue)

    # ── 3. Check triggers only to decide if email should be sent ──────────────
    triggers = await repository.get_matching_triggers(db, project_id, connection_id, issue_type)
    should_email = any(t.send_email for t in triggers) if triggers else False

    if should_email:
        from app.tasks.send_issue_email import send_issue_email
        send_issue_email.apply_async(
            kwargs=dict(
                issue_id=issue.id,
                project_id=project_id,
                org_id=org_id,
                database_name=database_name,
            ),
            ignore_result=True,
        )


# ─────────────────────────── ISSUE STATUS TRANSITIONS ─────────────────────────

_VALID_TRANSITIONS = {
    "open":         ["acknowledged", "closed"],
    "acknowledged": ["resolved", "closed"],
    "resolved":     ["closed", "open"],
    "closed":       ["open"],
}


async def _transition(db: AsyncSession, project_id: int, issue_id: int, new_status: str) -> dict:
    issue = await repository.get_issue_by_id(db, issue_id, project_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")
    allowed = _VALID_TRANSITIONS.get(issue.status, [])
    if new_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot move from '{issue.status}' to '{new_status}'. Allowed: {allowed}"
        )
    issue = await repository.set_issue_status(db, issue, new_status)
    await db.commit()
    return {"id": issue.id, "status": issue.status}


async def acknowledge_issue(db, project_id, issue_id):
    return await _transition(db, project_id, issue_id, "acknowledged")

async def resolve_issue(db, project_id, issue_id):
    return await _transition(db, project_id, issue_id, "resolved")

async def close_issue(db, project_id, issue_id):
    return await _transition(db, project_id, issue_id, "closed")

async def reopen_issue(db, project_id, issue_id):
    return await _transition(db, project_id, issue_id, "open")


async def list_issues(db: AsyncSession, project_id: int, status: str | None, page: int, per_page: int):
    items  = await repository.list_issues(db, project_id, status, page, per_page)
    counts = await repository.count_issues_by_status(db, project_id)
    total  = counts.get(status, 0) if status else sum(counts.values())
    return {
        "items":    [_issue_dict(i) for i in items],
        "total":    total,
        "page":     page,
        "per_page": per_page,
        "counts":   counts,
    }


async def get_issue(db: AsyncSession, project_id: int, issue_id: int):
    issue = await repository.get_issue_by_id(db, issue_id, project_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")
    return _issue_dict(issue)


def _issue_dict(issue) -> dict:
    return {
        "id":               issue.id,
        "project_id":       issue.project_id,
        "source_id":        issue.source_id,
        "connection_id":    issue.connection_id,
        "destination_id":   issue.destination_id,
        "event_id":         issue.event_id,
        "issue_type":       issue.issue_type,
        "status":           issue.status,
        "error_message":    issue.error_message,
        "response_status":  issue.response_status,
        "destination_url":  issue.destination_url,
        "connection_name":  issue.connection_name,
        "occurrence_count": issue.occurrence_count,
        "first_occurred_at": issue.first_occurred_at,
        "last_occurred_at":  issue.last_occurred_at,
        "acknowledged_at":   issue.acknowledged_at,
        "resolved_at":       issue.resolved_at,
        "closed_at":         issue.closed_at,
    }


# ─────────────────────────── TRIGGERS CRUD ────────────────────────────────────

async def list_triggers(db: AsyncSession, project_id: int):
    items = await repository.list_triggers(db, project_id)
    return [_trigger_dict(t) for t in items]


async def create_trigger(db: AsyncSession, project_id: int, user_id: int, payload: CreateTrigger):
    if payload.connection_scope == "specific" and not payload.connection_id:
        raise HTTPException(status_code=400, detail="connection_id required when scope is 'specific'")
    trigger = await repository.create_trigger(
        db,
        project_id=project_id,
        trigger_name=payload.trigger_name,
        connection_scope=payload.connection_scope,
        connection_id=payload.connection_id if payload.connection_scope == "specific" else None,
        trigger_on=payload.trigger_on,
        is_enabled=payload.is_enabled,
        send_email=payload.send_email,
        created_by=user_id,
    )
    await db.commit()
    await db.refresh(trigger)
    return _trigger_dict(trigger)


async def update_trigger(db: AsyncSession, project_id: int, trigger_id: int, payload: UpdateTrigger):
    trigger = await repository.get_trigger_by_id(db, trigger_id, project_id)
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    data = payload.model_dump(exclude_unset=True)
    trigger = await repository.update_trigger(db, trigger, data)
    await db.commit()
    return _trigger_dict(trigger)


async def delete_trigger(db: AsyncSession, project_id: int, trigger_id: int):
    trigger = await repository.get_trigger_by_id(db, trigger_id, project_id)
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    await repository.delete_trigger(db, trigger)
    await db.commit()
    return {"message": "Trigger deleted"}


async def toggle_trigger(db: AsyncSession, project_id: int, trigger_id: int):
    trigger = await repository.get_trigger_by_id(db, trigger_id, project_id)
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    trigger = await repository.update_trigger(db, trigger, {"is_enabled": not trigger.is_enabled})
    await db.commit()
    return {"is_enabled": trigger.is_enabled}


async def toggle_trigger_email(db: AsyncSession, project_id: int, trigger_id: int):
    trigger = await repository.get_trigger_by_id(db, trigger_id, project_id)
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    trigger = await repository.update_trigger(db, trigger, {"send_email": not trigger.send_email})
    await db.commit()
    return {"send_email": trigger.send_email}


def _trigger_dict(t) -> dict:
    return {
        "id":               t.id,
        "project_id":       t.project_id,
        "trigger_name":     t.trigger_name,
        "connection_scope": t.connection_scope,
        "connection_id":    t.connection_id,
        "trigger_on":       t.trigger_on,
        "is_enabled":       t.is_enabled,
        "send_email":       t.send_email,
        "created_at":       t.created_at,
    }