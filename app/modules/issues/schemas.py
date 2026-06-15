from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict

IssueType    = Literal["delivery_failure", "filtered", "destination_error"]
IssueStatus  = Literal["open", "acknowledged", "resolved", "closed"]
ScopeType    = Literal["all", "specific"]


class CreateTrigger(BaseModel):
    trigger_name:     str
    connection_scope: ScopeType         = "all"
    connection_id:    Optional[int]     = None
    trigger_on:       List[IssueType]   = ["delivery_failure"]
    is_enabled:       bool              = True
    send_email:       bool              = True


class UpdateTrigger(BaseModel):
    trigger_name:     Optional[str]           = None
    connection_scope: Optional[ScopeType]     = None
    connection_id:    Optional[int]            = None
    trigger_on:       Optional[List[IssueType]] = None
    is_enabled:       Optional[bool]           = None
    send_email:       Optional[bool]           = None


class TriggerResponse(BaseModel):
    id:               int
    project_id:       int
    trigger_name:     str
    connection_scope: str
    connection_id:    Optional[int]
    trigger_on:       list
    is_enabled:       bool
    send_email:       bool
    created_at:       datetime
    model_config = ConfigDict(from_attributes=True)


class IssueResponse(BaseModel):
    id:               int
    project_id:       int
    source_id:        int
    connection_id:    int
    destination_id:   int
    event_id:         str
    issue_type:       str
    status:           str
    error_message:    Optional[str]
    response_status:  Optional[int]
    destination_url:  str
    connection_name:  str
    occurrence_count: int
    first_occurred_at: datetime
    last_occurred_at:  datetime
    acknowledged_at:   Optional[datetime]
    resolved_at:       Optional[datetime]
    closed_at:         Optional[datetime]
    model_config = ConfigDict(from_attributes=True)


class IssueListResponse(BaseModel):
    items:    List[IssueResponse]
    total:    int
    page:     int
    per_page: int


class StatusCounts(BaseModel):
    open:         int = 0
    acknowledged: int = 0
    resolved:     int = 0
    closed:       int = 0