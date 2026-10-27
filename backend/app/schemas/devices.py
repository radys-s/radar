from __future__ import annotations

from datetime import datetime
from uuid import UUID

from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion
from app.schemas.snapshots import ObservationRead


class DeviceRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    id: UUID
    mac: str
    reported_name: str | None
    first_seen_at: datetime
    last_seen_at: datetime
    last_ip: str | None
    last_band: str | None
    last_link_rate_mbps: float | None
    last_rx_rate_mbps: float | None
    last_tx_rate_mbps: float | None
    active: bool | None


class DeviceHistory(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    device_id: UUID
    observations: list[ObservationRead]


class DeviceMerge(ApiModel):
    target_id: UUID
