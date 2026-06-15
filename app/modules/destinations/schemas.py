from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

AuthType = Literal["none", "basic_auth", "bearer_token", "api_key", "hmac", "custom_header"]

class CreateDestination(BaseModel):
    destination_name: str = Field(..., min_length=2, max_length=150)
    destination_url:  HttpUrl
    description:      Optional[str] = None
    auth_type:        AuthType       = "none"
    auth_config:      Optional[dict] = None

    @model_validator(mode="after")
    def validate_auth_config(self):
        t   = self.auth_type
        cfg = self.auth_config or {}

        if t == "none":
            return self

        if t == "basic_auth":
            if not cfg.get("username") or not cfg.get("password"):
                raise ValueError("basic auth type must have username and password value'")

        elif t == "bearer_token":
            if not cfg.get("token"):
                raise ValueError("bearer_token type must have token value'")

        elif t == "api_key":
            if not cfg.get("value"):
                raise ValueError("auth_config must contain 'value' for auth_type='api_key'")
            cfg.setdefault("header", "X-Api-Key")

        elif t == "hmac":
            if not cfg.get("secret"):
                raise ValueError("auth_config must contain 'secret' for auth_type='hmac'")
            cfg.setdefault("algorithm", "sha256")
            cfg.setdefault("header", "X-Signature")

        elif t == "custom_header":
            if not cfg.get("header") or not cfg.get("value"):
                raise ValueError("auth_config must contain 'header' and 'value' for auth_type='custom_header'")

        self.auth_config = cfg
        return self


class UpdateDestination(BaseModel):
    destination_name: Optional[str]  = Field(default=None, min_length=2, max_length=150)
    destination_url:  Optional[HttpUrl] = None
    description:      Optional[str]  = None
    auth_type:        Optional[AuthType] = None
    auth_config:      Optional[dict] = None


class ResponseOfDestination(BaseModel):
    id:               int
    project_id:       int
    destination_name: str
    destination_url:  str
    destination_type: str
    description:      Optional[str]
    auth_type:        str
    auth_config:      Optional[dict] 
    is_active:        bool
    created_by:       int
    created_at:       datetime
    model_config = ConfigDict(from_attributes=True)


class PaginatedDestination(BaseModel):
    items:    list[ResponseOfDestination]
    total:    int
    page:     int
    per_page: int
