from datetime import datetime
from typing import Optional,Any
from pydantic import BaseModel, ConfigDict

class DeduplicateRule(BaseModel):
    enabled:     bool = False
    match_type:  str  = "all_event_data"  
    fields:      list[str] = []
    window_value: int = 1
    window_unit:  str = "minutes" 

class FilterRule(BaseModel):
    enabled:    bool = False
    json_rules: dict = {}  

class DelayRule(BaseModel):
    enabled: bool = False
    seconds: int  = 0

class ConnectionRules(BaseModel):
    deduplicate: DeduplicateRule = DeduplicateRule()
    filter:      FilterRule      = FilterRule()
    delay:       DelayRule       = DelayRule()
    
    
class CreateConnection(BaseModel):
    connection_name: str
    source_id:       int
    destination_id:  int
    rules:           Optional[ConnectionRules] = None

class UpdateConnection(BaseModel):
    connection_name: Optional[str] = None
    is_active:       Optional[bool] = None
    rules:           Optional[ConnectionRules] = None


class ResponseOfConnection(BaseModel):
    id:              int
    project_id:      int
    connection_name: str
    source_id:       int
    destination_id:  int
    is_active:       bool
    created_by:      int
    created_at:      datetime
    rules:           Optional[dict] = None
    model_config = ConfigDict(from_attributes=True)


class PaginatedConnection(BaseModel):
    items:    list[ResponseOfConnection]
    total:    int
    page:     int
    per_page: int