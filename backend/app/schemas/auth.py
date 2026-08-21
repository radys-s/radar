from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion

UserRole = Literal["admin", "viewer"]
AccessRequestStatus = Literal["pending", "approved", "rejected", "claimed"]


class UserRead(ApiModel):
    id: UUID
    username: str
    display_name: str
    role: UserRole
    created_at: datetime


class BootstrapStatusRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    bootstrap_required: bool


class BootstrapAdminInput(ApiModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("username", "display_name")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class LoginInput(ApiModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class AuthResponse(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    user: UserRead
    csrf_token: str


class AccessRequestCreate(ApiModel):
    name: str = Field(min_length=2, max_length=100)
    reason: str = Field(min_length=5, max_length=1000)

    @field_validator("name", "reason")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value cannot be blank")
        return value


class AccessRequestCreated(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    request_id: UUID
    status: Literal["pending"] = "pending"
    status_code: str
    status_path: str
    created_at: datetime


class AccessRequestStatusRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    request_id: UUID
    name: str
    status: AccessRequestStatus
    created_at: datetime
    decided_at: datetime | None
    invite_token: str | None
    invite_expires_at: datetime | None


class AccessRequestAdminRead(ApiModel):
    id: UUID
    name: str
    reason: str
    status: AccessRequestStatus
    created_at: datetime
    decided_at: datetime | None
    claimed_at: datetime | None


class AccessRequestList(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    items: list[AccessRequestAdminRead]


class AccessRequestDecision(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    request: AccessRequestAdminRead


class InviteAcceptInput(ApiModel):
    token: str = Field(min_length=32, max_length=128)
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(min_length=10, max_length=128)

    @field_validator("token", "username")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()
