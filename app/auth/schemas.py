"""Pydantic schemas for authentication."""

from typing import Any, Dict, Optional
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, ConfigDict


# Client schemas
class ClientBase(BaseModel):
    """Base client schema."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=50)
    is_active: bool = True


class ClientCreate(ClientBase):
    """Schema for creating a new client."""

    pass


class ClientUpdate(BaseModel):
    """Schema for updating a client."""

    name: str | None = Field(None, min_length=1, max_length=255)
    slug: str | None = Field(None, min_length=1, max_length=50)
    is_active: bool | None = None


class ClientResponse(ClientBase):
    """Schema for client response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


# User schemas
class UserBase(BaseModel):
    """Base user schema."""

    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)


class UserCreate(UserBase):
    """Schema for creating a new user."""

    password: str = Field(..., min_length=8, max_length=100)
    client_id: uuid.UUID | None = None


class UserUpdate(BaseModel):
    """Schema for updating a user."""

    email: EmailStr | None = None
    full_name: str | None = Field(None, min_length=1, max_length=255)
    password: str | None = Field(None, min_length=8, max_length=100)
    is_active: bool | None = None
    client_id: uuid.UUID | None = None


class UserResponse(UserBase):
    """Schema for user response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    is_active: bool
    is_superuser: bool
    created_at: datetime
    updated_at: datetime
    client_id: uuid.UUID | None = None
    client: ClientResponse | None = None
    roles: list["RoleResponse"] = Field(default_factory=list)

class UserResponseCreate(UserBase):
    """Schema for user response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    is_active: bool
    is_superuser: bool
    created_at: datetime
    updated_at: datetime
    client_id: uuid.UUID | None = None


# Role schemas
class RoleBase(BaseModel):
    """Base role schema."""

    name: str = Field(..., min_length=1, max_length=50)
    description: str | None = None


class RoleCreate(RoleBase):
    """Schema for creating a new role."""

    permission_ids: list[uuid.UUID] = []


class RoleUpdate(BaseModel):
    """Schema for updating a role."""

    name: str | None = Field(None, min_length=1, max_length=50)
    description: str | None = None
    permission_ids: list[uuid.UUID] | None = None


class RoleResponse(RoleBase):
    """Schema for role response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    permissions: list["PermissionResponse"] = []


# Permission schemas
class PermissionBase(BaseModel):
    """Base permission schema."""

    resource: str = Field(..., min_length=1, max_length=50)
    action: str = Field(..., min_length=1, max_length=50)
    description: str | None = None


class PermissionCreate(PermissionBase):
    """Schema for creating a new permission."""

    pass


class PermissionResponse(PermissionBase):
    """Schema for permission response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime


# Authentication schemas
class Token(BaseModel):
    """Schema for JWT token response."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    """Schema for JWT token payload."""

    sub: str  # User ID
    exp: datetime
    type: str  # "access" or "refresh"


class LoginRequest(BaseModel):
    """Schema for login request."""

    email: EmailStr
    password: str


class RefreshTokenRequest(BaseModel):
    """Schema for refresh token request."""

    refresh_token: str


class AssignRolesRequest(BaseModel):
    """Schema for assigning roles to a user."""

    role_ids: list[uuid.UUID]

class RegisterUser(BaseModel):
    """Schema for creating a new client and its user."""
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=50)
    is_active: bool = True
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=100)

class ProfileCreate(BaseModel):
    name: str
    access_config: Optional[Dict[str, Any]] = None
    credentials: Optional[Dict[str, Any]] = None


class ProfileResponse(BaseModel):
    id: uuid.UUID
    name: str
    access_config: Optional[Dict[str, Any]]
    credentials: Optional[Dict[str, Any]]

    class Config:
        from_attributes = True

class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    access_config: Optional[Dict[str, Any]] = None
    credentials: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
