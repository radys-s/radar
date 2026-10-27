from __future__ import annotations

from datetime import datetime
from ipaddress import ip_address
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.core.time import ensure_utc
from app.schemas.common import ApiModel, SCHEMA_VERSION, SchemaVersion, normalize_mac


class SnapshotSourceInput(ApiModel):
    source_key: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["router_ui_visible", "local_probe", "remote_probe"]

    @field_validator("source_key", "name")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class ClientObservationInput(ApiModel):
    mac: str
    ip: str | None = None
    reported_name: str | None = Field(default=None, max_length=255)
    band: str | None = Field(default=None, max_length=32)
    link_rate_mbps: float | None = Field(default=None, ge=0)
    rx_rate_mbps: float | None = Field(default=None, ge=0)
    tx_rate_mbps: float | None = Field(default=None, ge=0)
    connected_seconds: int | None = Field(default=None, ge=0)
    active: bool | None = None
    rtt_ms: float | None = Field(default=None, ge=0)
    rtt_jitter_ms: float | None = Field(default=None, ge=0)
    loss_ratio: float | None = Field(default=None, ge=0, le=1)
    # BSSID -> dBm heard by the device itself; only sent for own-device networks.
    wifi_scan: dict[str, float] | None = Field(default=None, max_length=256)

    @field_validator("mac")
    @classmethod
    def validate_mac(cls, value: str) -> str:
        return normalize_mac(value)

    @field_validator("wifi_scan")
    @classmethod
    def validate_wifi_scan(cls, value: dict[str, float] | None) -> dict[str, float] | None:
        if not value:
            return None
        readings: dict[str, float] = {}
        for bssid, dbm in value.items():
            if not -110.0 <= dbm <= -10.0:
                raise ValueError("wifi_scan readings must be between -110 and -10 dBm")
            readings[normalize_mac(bssid)] = float(dbm)
        return readings

    @field_validator("ip")
    @classmethod
    def validate_ip(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return str(ip_address(value.strip()))

    @field_validator("reported_name", "band")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class SnapshotCreate(ApiModel):
    schema_version: SchemaVersion
    idempotency_key: str = Field(min_length=1, max_length=128)
    captured_at: datetime
    source: SnapshotSourceInput
    clients: list[ClientObservationInput] = Field(min_length=1, max_length=2048)

    @field_validator("idempotency_key")
    @classmethod
    def strip_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("idempotency_key cannot be blank")
        return value

    @field_validator("captured_at")
    @classmethod
    def require_utc_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("captured_at must include a timezone")
        return ensure_utc(value)

    @model_validator(mode="after")
    def require_unique_devices(self) -> SnapshotCreate:
        macs = [client.mac for client in self.clients]
        if len(macs) != len(set(macs)):
            raise ValueError("clients must contain each MAC address at most once")
        return self


class SnapshotCreated(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    snapshot_id: UUID
    idempotency_key: str
    captured_at: datetime
    observation_count: int
    duplicate: bool


class ObservationRead(ApiModel):
    schema_version: SchemaVersion = SCHEMA_VERSION
    id: UUID
    captured_at: datetime
    ip: str | None
    reported_name: str | None
    band: str | None
    link_rate_mbps: float | None
    rx_rate_mbps: float | None
    tx_rate_mbps: float | None
    connected_seconds: int | None
    active: bool | None
    rtt_ms: float | None = None
    rtt_jitter_ms: float | None = None
    loss_ratio: float | None = None

