from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion


class CalibrationSessionCreate(ApiModel):
    schema_version: SchemaVersion
    device_id: UUID
    zone_id: UUID


class CalibrationSessionRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    id: UUID
    device_id: UUID
    zone_id: UUID
    status: Literal["active", "completed", "cancelled"]
    started_at: datetime
    stopped_at: datetime | None
    sample_count: int
    usable_sample_count: int
