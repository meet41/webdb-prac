from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.projects.repository import (
    check_project_active,
    get_organization_by_id,
    get_org_member,
    get_all_org_projects,
)
from app.modules.sources import repository as source_repo
from app.modules.destinations import repository as dest_repo
from app.modules.connections import repository as conn_repo
from app.modules.issues import repository as issue_repo
from app.modules.organizations import repository as org_repo
from app.core.db.tenant_db import get_tenant_async_session

from app.core.mongodb.collections import (
    get_event_status_counts,
    get_events_per_day,
    get_top_sources_by_volume,
    get_total_event_count,
    get_hourly_traffic_heatmap,
    get_latency_stats,
    get_connection_delivery_stats,
    get_recent_activity,
    get_org_event_totals,
    get_org_events_per_day,
    get_org_recent_activity,
)

from app.modules.dashboard.schemas import (
    ProjectDashboardData,
    ResourceCounts,
    IssueCounts,
    EventCounts,
    EventDayPoint,
    TopSource,
    HeatmapCell,
    LatencyDayPoint,
    ConnectionStat,
    ActivityItem,
    OrgDashboardData,
    ProjectSummary,
)


async def get_project_dashboard(
    tenant_db: AsyncSession,
    organization_id: int,
    project_id: int,
    org_id: int,
    days: int = 14,
    source_id: int | None = None,
) -> ProjectDashboardData:
    """Aggregate stats for a project's dashboard.

    `org_id` is the same as `organization_id` here, kept separate because
    MongoDB collections are keyed by org_id while MySQL tenant tables filter
    by organization_id — for this platform they are the same value, but the
    explicit naming keeps intent clear at call sites.
    """

    project = await check_project_active(
        tenant_db=tenant_db, organization_id=organization_id, project_id=project_id
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    source_token: str | None = None
    if source_id:
        source = await source_repo.get_source_by_id(tenant_db, source_id, project_id)
        if source:
            source_token = source.source_token

    # ── Resource counts (MySQL tenant DB) ──────────────────────────────────
    sources_total = await source_repo.count_sources(tenant_db, project_id)
    sources_active = await source_repo.count_sources(tenant_db, project_id, is_active=True)

    destinations_total = await dest_repo.count_destinations(tenant_db, project_id)
    destinations_active = await dest_repo.count_destinations(tenant_db, project_id, is_active=True)

    connections_total = await conn_repo.count_connections(tenant_db, project_id)
    connections_active = await conn_repo.count_connections(tenant_db, project_id, is_active=True)

    resources = ResourceCounts(
        sources_total=sources_total,
        sources_active=sources_active,
        destinations_total=destinations_total,
        destinations_active=destinations_active,
        connections_total=connections_total,
        connections_active=connections_active,
    )

    # ── Issue counts (MySQL tenant DB) ─────────────────────────────────────
    raw_issue_counts = await issue_repo.count_issues_by_status(tenant_db, project_id)
    issues = IssueCounts(
        open=raw_issue_counts.get("open", 0),
        acknowledged=raw_issue_counts.get("acknowledged", 0),
        resolved=raw_issue_counts.get("resolved", 0),
        closed=raw_issue_counts.get("closed", 0),
    )

    # ── Issue triggers (MySQL tenant DB) ───────────────────────────────────
    triggers = await issue_repo.list_triggers(tenant_db, project_id)
    triggers_total = len(triggers)
    triggers_enabled = sum(1 for t in triggers if t.is_enabled)

    # ── Event status counts (MongoDB) ──────────────────────────────────────
    raw_event_counts = await get_event_status_counts(org_id, project_id, source_token=source_token)
    events_today = EventCounts(
        delivered=raw_event_counts.get("delivered", 0),
        failed=raw_event_counts.get("failed", 0),
        queued=raw_event_counts.get("queued", 0),
        filtered=raw_event_counts.get("filtered", 0),
        no_connections=raw_event_counts.get("no_connections", 0),
    )

    events_total = await get_total_event_count(org_id, project_id, source_token=source_token)

    # ── Event time series (MongoDB, last N days) ───────────────────────────
    raw_series = await get_events_per_day(org_id, project_id, days=days, source_token=source_token)
    events_timeseries = [EventDayPoint(**point) for point in raw_series]

    # ── Top sources by volume (MongoDB) ────────────────────────────────────
    raw_top_sources = await get_top_sources_by_volume(org_id, project_id, limit=5)

    # Load all sources once — used for source-name lookups and recent activity
    all_sources = await source_repo.list_sources(tenant_db, project_id, page=1, per_page=500)
    token_name_map: dict[str, str] = {s.source_token: s.source_name for s in all_sources}

    top_sources = [
        TopSource(
            source_token=row["source_token"] or "unknown",
            source_name=token_name_map.get(row["source_token"], row["source_token"]),
            count=row["count"],
        )
        for row in raw_top_sources
    ]

    # ── Success rate (overall, based on delivered vs delivered+failed) ─────
    delivered = events_today.delivered
    failed = events_today.failed
    denom = delivered + failed
    success_rate = round((delivered / denom) * 100, 1) if denom else 0.0

    # ── Hourly traffic heatmap (MongoDB) ───────────────────────────────────
    raw_heatmap = await get_hourly_traffic_heatmap(org_id, project_id, days=min(days, 7) or 7, source_token=source_token)
    heatmap = [HeatmapCell(**cell) for cell in raw_heatmap]

    # ── Latency / delivery success trend (MongoDB) ─────────────────────────
    raw_latency = await get_latency_stats(org_id, project_id, days=days, source_token=source_token)
    latency_series = [LatencyDayPoint(**point) for point in raw_latency["series"]]

    # ── Per-connection delivery stats (MongoDB + MySQL for names) ─────────
    raw_conn_stats = await get_connection_delivery_stats(org_id, project_id, days=days, source_id=source_id)
    connection_name_map: dict[int, str] = {}
    for row in raw_conn_stats:
        conn_obj = await conn_repo.get_connection_by_id(tenant_db, row["connection_id"], project_id)
        if conn_obj:
            connection_name_map[row["connection_id"]] = conn_obj.connection_name

    connection_stats = [
        ConnectionStat(
            connection_id=row["connection_id"],
            connection_name=connection_name_map.get(row["connection_id"], f"Connection #{row['connection_id']}"),
            destination_url=row.get("destination_url"),
            total=row["total"],
            success=row["success"],
            failed=row["failed"],
            success_rate=row["success_rate"],
        )
        for row in raw_conn_stats
    ]

    # ── Recent activity feed (MongoDB) ──────────────────────────────────────
    raw_activity = await get_recent_activity(org_id, project_id, limit=15, source_token=source_token)
    recent_activity = [
        ActivityItem(
            event_id=row["event_id"],
            project_id=project_id,
            project_name=project.project_name,
            source_token=row["source_token"],
            source_name=token_name_map.get(row["source_token"], row["source_token"]),
            status=row["status"],
            received_at=row["received_at"],
            provider_event_id=row.get("provider_event_id"),
        )
        for row in raw_activity
    ]

    return ProjectDashboardData(
        project_id=project.id,
        project_name=project.project_name,
        resources=resources,
        issues=issues,
        events_total=events_total,
        events_today=events_today,
        events_timeseries=events_timeseries,
        top_sources=top_sources,
        success_rate=success_rate,
        triggers_total=triggers_total,
        triggers_enabled=triggers_enabled,
        heatmap=heatmap,
        latency_series=latency_series,
        connection_stats=connection_stats,
        recent_activity=recent_activity,
    )


# ── Organization-wide (OWNER) dashboard ─────────────────────────────────────

async def get_org_dashboard(
    parent_db: AsyncSession,
    organization_id: int,
    user_id: int,
    days: int = 14,
) -> OrgDashboardData:
    """Aggregate organization-wide stats across all projects. OWNER only."""

    member = await get_org_member(db=parent_db, user_id=user_id, organization_id=organization_id)
    if not member or member.role != "OWNER":
        raise HTTPException(status_code=403, detail="Only organization owners can view this dashboard")

    org = await get_organization_by_id(db=parent_db, organization_id=organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # ── Members & join requests ─────────────────────────────────────────────
    all_members = await org_repo.get_all_org_members(parent_db, organization_id)
    member_count = len(all_members)
    pending_join_requests = await org_repo.count_pending_join_requests(parent_db, organization_id)

    # ── All projects in this org (tenant DB) ────────────────────────────────
    async with get_tenant_async_session(org.database_name) as tenant_db:
        projects = await get_all_org_projects(tenant_db=tenant_db, organization_id=organization_id, limit=500, offset=0)

        resources = ResourceCounts()
        issues = IssueCounts()
        project_summaries: list[ProjectSummary] = []
        project_ids: list[int] = []

        for project in projects:
            project_ids.append(project.id)

            p_sources_total = await source_repo.count_sources(tenant_db, project.id)
            p_destinations_total = await dest_repo.count_destinations(tenant_db, project.id)
            p_connections_total = await conn_repo.count_connections(tenant_db, project.id)

            p_sources_active = await source_repo.count_sources(tenant_db, project.id, is_active=True)
            p_destinations_active = await dest_repo.count_destinations(tenant_db, project.id, is_active=True)
            p_connections_active = await conn_repo.count_connections(tenant_db, project.id, is_active=True)

            resources.sources_total += p_sources_total
            resources.sources_active += p_sources_active
            resources.destinations_total += p_destinations_total
            resources.destinations_active += p_destinations_active
            resources.connections_total += p_connections_total
            resources.connections_active += p_connections_active

            p_issue_counts = await issue_repo.count_issues_by_status(tenant_db, project.id)
            issues.open += p_issue_counts.get("open", 0)
            issues.acknowledged += p_issue_counts.get("acknowledged", 0)
            issues.resolved += p_issue_counts.get("resolved", 0)
            issues.closed += p_issue_counts.get("closed", 0)

            p_events_total = await get_total_event_count(organization_id, project.id)
            p_event_counts = await get_event_status_counts(organization_id, project.id)
            p_delivered = p_event_counts.get("delivered", 0)
            p_failed = p_event_counts.get("failed", 0)
            p_denom = p_delivered + p_failed
            p_success_rate = round((p_delivered / p_denom) * 100, 1) if p_denom else 0.0

            project_summaries.append(ProjectSummary(
                project_id=project.id,
                project_name=project.project_name,
                sources_total=p_sources_total,
                destinations_total=p_destinations_total,
                connections_total=p_connections_total,
                events_total=p_events_total,
                issues_open=p_issue_counts.get("open", 0),
                success_rate=p_success_rate,
            ))

    # ── Org-wide event totals (MongoDB, across all projects) ────────────────
    org_event_totals = await get_org_event_totals(organization_id, project_ids)
    raw_status = org_event_totals["by_status"]
    events_today = EventCounts(
        delivered=raw_status.get("delivered", 0),
        failed=raw_status.get("failed", 0),
        queued=raw_status.get("queued", 0),
        filtered=raw_status.get("filtered", 0),
        no_connections=raw_status.get("no_connections", 0),
    )
    events_total = org_event_totals["total"]

    delivered = events_today.delivered
    failed = events_today.failed
    denom = delivered + failed
    success_rate = round((delivered / denom) * 100, 1) if denom else 0.0

    # ── Org-wide event time series ──────────────────────────────────────────
    raw_series = await get_org_events_per_day(organization_id, project_ids, days=days)
    events_timeseries = [EventDayPoint(**point) for point in raw_series]

    # ── Org-wide recent activity ────────────────────────────────────────────
    project_name_map = {p.project_id: p.project_name for p in project_summaries}
    raw_activity = await get_org_recent_activity(organization_id, project_ids, limit=20)
    recent_activity = [
        ActivityItem(
            event_id=row["event_id"],
            project_id=row["project_id"],
            project_name=project_name_map.get(row["project_id"], f"Project #{row['project_id']}"),
            source_token=row["source_token"],
            status=row["status"],
            received_at=row["received_at"],
        )
        for row in raw_activity
    ]

    return OrgDashboardData(
        organization_id=org.id,
        organization_name=org.organization_name,
        member_count=member_count,
        pending_join_requests=pending_join_requests,
        projects_total=len(projects),
        resources=resources,
        issues=issues,
        events_total=events_total,
        events_today=events_today,
        events_timeseries=events_timeseries,
        success_rate=success_rate,
        projects=project_summaries,
        recent_activity=recent_activity,
    )