from pydantic import BaseModel, Field, ConfigDict
from datetime import datetime

class CreateProject(BaseModel):
    project_name : str = Field(..., min_length=3, example="Project Name")

class UpdateProject(CreateProject):
    pass

# class ProjectResponse(BaseModel):
#     model_config = ConfigDict(from_attributes=True)

#     id : int = Field(...)
#     project_name : str = Field(...)
#     created_by : int = Field(...)
#     created_at : datetime = Field(...)

# class CreateProjectResponse(BaseModel):
#     model_config = ConfigDict(from_attributes=True)

#     id : int = Field(...)
#     project_name : str = Field(...)
#     organization_id : int = Field(...)
#     created_at : datetime = Field(...)
#     created_by : int = Field(...)

class GiveProjectAccess(BaseModel):
    user_ids : list[int]

class RevokeProjectAccess(GiveProjectAccess):
    pass    