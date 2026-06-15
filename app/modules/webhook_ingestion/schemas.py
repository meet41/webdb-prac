from pydantic import BaseModel
from typing import Any, Optional
from datetime import datetime


class WebhookEventSchema(BaseModel):
    event_id:      str
    source_id:     int
    source_token:  str
    project_id:    int
    headers:       dict
    payload:       Any
    received_at:   datetime
    status:        str = "received"  


class DeliveryAttemptSchema(BaseModel):
    attempt_id:        str
    event_id:          str
    source_id:         int
    destination_id:    int
    destination_url:   str
    request_headers:   dict
    response_status:   Optional[int]
    response_body:     Optional[str]
    success:           bool
    attempted_at:      datetime
    error_message:     Optional[str] = None
