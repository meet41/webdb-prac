from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, model_validator

AuthType = Literal["none", "secret_key", "hmac", "basic_auth", "bearer_token", "api_key"]


class CreateSource(BaseModel):
    source_name:  str
    description:  Optional[str] = None
    auth_type:    AuthType       = "none"
    auth_config:  Optional[dict] = None 
    event_id_path: Optional[str] = None  

    @model_validator(mode="after")
    def validate_auth_config(self):
        chk_auth_type   = self.auth_type
        chk_config = self.auth_config or {}

        if chk_auth_type == "none":
            return self

        if chk_auth_type == "secret_key":
            if not chk_config.get("secret"):
                raise ValueError("auth_config must contain 'secret' for auth_type='secret_key'")

        elif chk_auth_type == "hmac":
            if not chk_config.get("secret"):
                raise ValueError("auth_config must contain 'secret' for auth_type='hmac'")
            chk_config.setdefault("algorithm", "sha256")
            chk_config.setdefault("header", "X-Signature")

        elif chk_auth_type == "basic_auth":
            if not chk_config.get("username") or not chk_config.get("password"):
                raise ValueError("auth_config must contain 'username' and 'password' for auth_type='basic_auth'")

        elif chk_auth_type == "bearer_token":
            if not chk_config.get("token"):
                raise ValueError("auth_config must contain 'token' for auth_type='bearer_token'")

        elif chk_auth_type == "api_key":
            if not chk_config.get("value"):
                raise ValueError("auth_config must contain 'value' for auth_type='api_key'")
            chk_config.setdefault("header", "X-Api-Key")

        self.auth_config = chk_config
        return self


class UpdateSource(BaseModel):
    source_name:  Optional[str]  = None
    description:  Optional[str]  = None
    auth_type:    Optional[AuthType] = None
    auth_config:  Optional[dict] = None
    event_id_path: Optional[str] = None


class ResponseOfSource(BaseModel):
    id:           int
    project_id:   int
    source_name:  str
    source_token: str
    ingestion_url: str
    description:  Optional[str]
    auth_type:    str
    auth_config:  Optional[dict]   
    is_active:    int
    created_by:   int
    created_at:   datetime
    connection_count: int = 0
    request_count: Optional[int] = 0
    model_config = ConfigDict(from_attributes=True)


class SourceToggleResponse(BaseModel):
    is_active: int
    message:   str


class SourcePaginate(BaseModel):
    items:    list[ResponseOfSource]
    total:    int
    page:     int
    per_page: int

class BulkRetryPayload(BaseModel):
    event_ids: List[str]
