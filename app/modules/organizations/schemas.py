from pydantic import BaseModel,ConfigDict
from typing import Optional
from datetime import datetime

class CreateOrganization(BaseModel):
    organization_name:str

class JoinOrganization(BaseModel):
    organization_code:str

class DeleteOrganization(BaseModel):
    org_id:int 
    
class ApproveRequest(BaseModel):
    request_id:int
    project_ids:list[int]

class RejectRequest(BaseModel):
    request_id:int

class MessageResponse(BaseModel):
    message:str

class OrganizationResponse(BaseModel):
    model_config=ConfigDict(from_attributes=True) #In all response schemas add: read data from SQLAlchemy model objects directly — without this your responses will throw errors.
    id:int
    organization_name:str
    organization_code:str
    db_status:Optional[str]="PENDING"
    created_at:datetime

class JoinRequestResponse(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:int
    organization_id:int
    user_id:int
    name: Optional[str] = None
    status:Optional[str]="PENDING"
    requested_at:datetime
    
    
class RemoveMember(BaseModel):
    user_id: int


class DomainRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    organization_id: int
    domain: str
    subdomains: list[str]

class AddSubdomainRequest(BaseModel):
    subdomain: str

class RemoveSubdomainRequest(BaseModel):
    subdomain: str