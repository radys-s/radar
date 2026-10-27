from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion


class NetworkRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    id: UUID
    name: str
    gateway_mac: str | None
    gateway_ip: str | None
    trusted: bool
    scope: Literal["lan", "own_device"] = "lan"
    first_seen_at: datetime
    last_seen_at: datetime


class ActiveNetworkRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    # None: the computer's network could not be identified at all.
    network: NetworkRead | None
    # True while data recorded before networks existed is still unassigned, so
    # the UI can offer to bind it to this network.
    legacy_available: bool


class NetworkTrust(ApiModel):
    schema_version: SchemaVersion
    adopt_legacy: bool = False
    # "own_device": a network that is not the user's (school, hotel). Radar then
    # reads only this computer's own Wi-Fi view and never contacts other devices.
    scope: Literal["lan", "own_device"] = "lan"


class NetworkRename(ApiModel):
    schema_version: SchemaVersion
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name cannot be blank")
        return value
