from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field, field_validator

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion, normalize_mac


class ProbeNodeCreate(ApiModel):
    schema_version: SchemaVersion
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name cannot be blank")
        return value


class ProbeNodeRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    id: UUID
    name: str
    source_key: str
    network_id: UUID | None
    created_at: datetime
    last_seen_at: datetime | None


class ProbeNodeCreated(ProbeNodeRead):
    # Shown exactly once; only its hash is stored.
    key: str


class ProbeTarget(ApiModel):
    mac: str
    ip: str

    @field_validator("mac")
    @classmethod
    def mac_shape(cls, value: str) -> str:
        return normalize_mac(value)


class ProbeTargets(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    targets: list[ProbeTarget]
