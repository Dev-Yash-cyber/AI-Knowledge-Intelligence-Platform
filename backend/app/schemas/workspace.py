"""Workspace and membership schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

WorkspaceRole = Literal["owner", "admin", "member"]


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class WorkspaceResponse(BaseModel):
    id: str
    name: str
    slug: str
    role: WorkspaceRole
    created_at: datetime


class WorkspaceMemberAddRequest(BaseModel):
    email: EmailStr
    role: WorkspaceRole = "member"


class WorkspaceMemberUpdateRequest(BaseModel):
    role: WorkspaceRole


class WorkspaceMemberResponse(BaseModel):
    user_id: str
    email: EmailStr
    full_name: str
    role: WorkspaceRole
    created_at: datetime
