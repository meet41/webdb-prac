from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from app.modules.issues.models import Issue, IssueTrigger


# ─────────────────────────── ISSUES ───────────────────────────────────────────

async def get_open_issue_for_connection(
    db: AsyncSession, project_id: int, connection_id: int, issue_type: str
) -> Issue | None:
    """Return existing open/acknowledged issue for this connection+type, if any."""
    result = await db.execute(
        select(Issue).where(
            Issue.project_id == project_id,
            Issue.connection_id == connection_id,
            Issue.issue_type == issue_type,
            Issue.status.in_(["open", "acknowledged"]),
        ).order_by(Issue.id.desc())
    )
    return result.scalars().first()


async def get_open_issue_for_source(
    db: AsyncSession, project_id: int, source_id: int, issue_type: str
) -> Issue | None:
    result = await db.execute(
        select(Issue).where(
            Issue.project_id == project_id,
            Issue.source_id == source_id,
            Issue.connection_id.is_(None),
            Issue.issue_type == issue_type,
            Issue.status.in_(["open", "acknowledged"]),
        ).order_by(Issue.id.desc())
    )
    return result.scalars().first()


async def create_issue(db: AsyncSession, **kwargs) -> Issue:
    issue = Issue(**kwargs)
    db.add(issue)
    await db.flush()
    await db.refresh(issue)
    return issue


async def increment_issue(db: AsyncSession, issue: Issue) -> Issue:
    issue.occurrence_count += 1
    issue.last_occurred_at = datetime.now(timezone.utc)
    db.add(issue)
    await db.flush()
    await db.refresh(issue)
    return issue


async def list_issues(
    db: AsyncSession,
    project_id: int,
    status: str | None = None,
    page: int = 1,
    per_page: int = 20,
) -> list[Issue]:
    q = select(Issue).where(Issue.project_id == project_id)
    if status:
        q = q.where(Issue.status == status)
    q = q.order_by(Issue.last_occurred_at.desc()).offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(q)
    return list(result.scalars().all())


async def count_issues_by_status(db: AsyncSession, project_id: int) -> dict:
    result = await db.execute(
        select(Issue.status, func.count(Issue.id))
        .where(Issue.project_id == project_id)
        .group_by(Issue.status)
    )
    counts = {"open": 0, "acknowledged": 0, "resolved": 0, "closed": 0}
    for status, cnt in result.all():
        if status in counts:
            counts[status] = cnt
    return counts


async def get_issue_by_id(db: AsyncSession, issue_id: int, project_id: int) -> Issue | None:
    result = await db.execute(
        select(Issue).where(Issue.id == issue_id, Issue.project_id == project_id)
    )
    return result.scalar_one_or_none()


async def set_issue_status(
    db: AsyncSession, issue: Issue, new_status: str
) -> Issue:
    issue.status = new_status
    now = datetime.now(timezone.utc)

    if new_status == "acknowledged":
        issue.acknowledged_at = now

    elif new_status == "resolved":
        issue.resolved_at = now

    elif new_status == "closed":
        issue.closed_at = now

    elif new_status == "open":
        # FIX: clear stale timestamps when an issue is reopened so the UI
        # does not show old acknowledged_at / resolved_at / closed_at values.
        issue.acknowledged_at = None
        issue.resolved_at     = None
        issue.closed_at       = None

    db.add(issue)
    await db.flush()
    await db.refresh(issue)
    return issue


# ─────────────────────────── TRIGGERS ─────────────────────────────────────────

async def get_matching_triggers(
    db: AsyncSession, project_id: int, connection_id: int, issue_type: str
) -> list[IssueTrigger]:
    """Return enabled triggers that match this connection and issue type."""
    result = await db.execute(
        select(IssueTrigger).where(
            IssueTrigger.project_id == project_id,
            IssueTrigger.is_enabled == True,
        )
    )
    all_triggers = result.scalars().all()
    matched = []
    for t in all_triggers:
        scope_ok = t.connection_scope == "all" or t.connection_id == connection_id
        type_ok  = issue_type in (t.trigger_on or [])
        if scope_ok and type_ok:
            matched.append(t)
    return matched


async def list_triggers(db: AsyncSession, project_id: int) -> list[IssueTrigger]:
    result = await db.execute(
        select(IssueTrigger)
        .where(IssueTrigger.project_id == project_id)
        .order_by(IssueTrigger.created_at.desc())
    )
    return list(result.scalars().all())


async def get_trigger_by_id(
    db: AsyncSession, trigger_id: int, project_id: int
) -> IssueTrigger | None:
    result = await db.execute(
        select(IssueTrigger).where(
            IssueTrigger.id == trigger_id,
            IssueTrigger.project_id == project_id,
        )
    )
    return result.scalar_one_or_none()


async def create_trigger(db: AsyncSession, **kwargs) -> IssueTrigger:
    trigger = IssueTrigger(**kwargs)
    db.add(trigger)
    await db.flush()
    await db.refresh(trigger)
    return trigger


async def update_trigger(
    db: AsyncSession, trigger: IssueTrigger, data: dict
) -> IssueTrigger:
    for k, v in data.items():
        setattr(trigger, k, v)
    db.add(trigger)
    await db.flush()
    await db.refresh(trigger)
    return trigger


async def delete_trigger(db: AsyncSession, trigger: IssueTrigger) -> None:
    await db.delete(trigger)
    await db.flush()