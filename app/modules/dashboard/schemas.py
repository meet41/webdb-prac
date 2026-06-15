from typing import Optional
from datetime import datetime
from pydantic import BaseModel


class ResourceCounts(BaseModel):
    sources_total: int = 0
    sources_active: int = 0
    destinations_total: int = 0
    destinations_active: int = 0
    connections_total: int = 0
    connections_active: int = 0


class IssueCounts(BaseModel):
    open: int = 0
    acknowledged: int = 0
    resolved: int = 0
    closed: int = 0


class EventCounts(BaseModel):
    delivered: int = 0
    failed: int = 0
    queued: int = 0
    filtered: int = 0
    no_connections: int = 0


class EventDayPoint(BaseModel):
    date: str
    delivered: int = 0
    failed: int = 0
    queued: int = 0
    filtered: int = 0
    no_connections: int = 0


class TopSource(BaseModel):
    source_token: str
    source_name: Optional[str] = None
    count: int = 0


class HeatmapCell(BaseModel):
    dow: int  # 0=Mon..6=Sun
    hour: int  # 0-23
    count: int = 0


class LatencyDayPoint(BaseModel):
    date: str
    total: int = 0
    success: int = 0
    failed: int = 0
    success_rate: float = 0.0


class ConnectionStat(BaseModel):
    connection_id: int
    connection_name: Optional[str] = None
    destination_url: Optional[str] = None
    total: int = 0
    success: int = 0
    failed: int = 0
    success_rate: float = 0.0


class ActivityItem(BaseModel):
    event_id: Optional[str] = None
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    source_token: Optional[str] = None
    source_name: Optional[str] = None
    status: Optional[str] = None
    received_at: Optional[datetime] = None
    provider_event_id: Optional[str] = None


class ProjectDashboardData(BaseModel):
    project_id: int
    project_name: str
    resources: ResourceCounts
    issues: IssueCounts
    events_total: int
    events_today: EventCounts
    events_timeseries: list[EventDayPoint]
    top_sources: list[TopSource]
    success_rate: float = 0.0
    triggers_total: int = 0
    triggers_enabled: int = 0
    heatmap: list[HeatmapCell] = []
    latency_series: list[LatencyDayPoint] = []
    connection_stats: list[ConnectionStat] = []
    recent_activity: list[ActivityItem] = []


# ── Org-level (OWNER) dashboard ────────────────────────────────────────────

class ProjectSummary(BaseModel):
    project_id: int
    project_name: str
    sources_total: int = 0
    destinations_total: int = 0
    connections_total: int = 0
    events_total: int = 0
    issues_open: int = 0
    success_rate: float = 0.0


class OrgDashboardData(BaseModel):
    organization_id: int
    organization_name: str
    member_count: int = 0
    pending_join_requests: int = 0
    projects_total: int = 0
    resources: ResourceCounts
    issues: IssueCounts
    events_total: int
    events_today: EventCounts
    events_timeseries: list[EventDayPoint]
    success_rate: float = 0.0
    projects: list[ProjectSummary] = []
    recent_activity: list[ActivityItem] = []