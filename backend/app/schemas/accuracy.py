from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion
from app.schemas.locations import ZoneReference


class ZoneAccuracy(ApiModel):
    zone: ZoneReference
    tested: int = Field(ge=0)
    correct: int = Field(ge=0)
    accuracy: float | None = Field(default=None, ge=0, le=1)


class ConfusionCell(ApiModel):
    actual_zone_id: UUID
    predicted_zone_id: UUID | None
    count: int = Field(ge=1)


class DeviceAccuracy(ApiModel):
    device_id: UUID
    status: Literal["evaluated", "insufficient_data"]
    reason: str | None = None
    tested: int = Field(default=0, ge=0)
    correct: int = Field(default=0, ge=0)
    accuracy: float | None = Field(default=None, ge=0, le=1)
    zones: list[ZoneAccuracy] = Field(default_factory=list)
    confusion: list[ConfusionCell] = Field(default_factory=list)


class AccuracyReport(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    method: Literal["leave_one_session_out"] = "leave_one_session_out"
    devices: list[DeviceAccuracy]
    # Remote probe nodes whose measurements went into this evaluation.
    probe_nodes_used: int = Field(default=0, ge=0)
