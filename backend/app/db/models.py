from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utc_now
from app.db.base import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    # Only a registered remote probe node has these: the hash of its key and the
    # network it was registered on. Every other source keeps them NULL.
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    network_id: Mapped[str | None] = mapped_column(
        ForeignKey("networks.id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Network(Base):
    """A local network Radar has seen, identified by its gateway's MAC address.

    Measurements only make sense within one network: a fingerprint taken behind
    one router says nothing about rooms behind another. `trusted` is the consent
    gate - nothing is probed or stored on a network the user has not confirmed
    is theirs. A row with no `gateway_mac` is the legacy network that holds data
    recorded before networks existed, until the user binds it to a real gateway.
    """

    __tablename__ = "networks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    gateway_mac: Mapped[str | None] = mapped_column(String(17), unique=True)
    gateway_ip: Mapped[str | None] = mapped_column(String(45))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    trusted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # `lan`: the user's own network, other devices may be probed. `own_device`:
    # a network that is not theirs (a school's eduroam); only this computer's own
    # Wi-Fi card is read and nobody else is ever contacted.
    scope: Mapped[str] = mapped_column(String(16), default="lan", server_default="lan", nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    mac: Mapped[str] = mapped_column(String(17), unique=True, nullable=False)
    reported_name: Mapped[str | None] = mapped_column(String(255))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Set when the user says this MAC is the same hardware as another device
    # (phones rotate their MAC); new observations of it land on the target.
    merged_into_id: Mapped[str | None] = mapped_column(
        ForeignKey("devices.id", ondelete="RESTRICT", name="fk_devices_merged_into")
    )

    observations: Mapped[list[Observation]] = relationship(back_populates="device")


class SnapshotBatch(Base):
    __tablename__ = "snapshot_batches"
    __table_args__ = (
        UniqueConstraint("source_id", "idempotency_key", name="uq_snapshot_source_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    observations: Mapped[list[Observation]] = relationship(back_populates="snapshot_batch")


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("snapshot_batch_id", "device_id", name="uq_observation_batch_device"),
        CheckConstraint("link_rate_mbps IS NULL OR link_rate_mbps >= 0", name="ck_observation_link_rate"),
        CheckConstraint("rx_rate_mbps IS NULL OR rx_rate_mbps >= 0", name="ck_observation_rx_rate"),
        CheckConstraint("tx_rate_mbps IS NULL OR tx_rate_mbps >= 0", name="ck_observation_tx_rate"),
        CheckConstraint("connected_seconds IS NULL OR connected_seconds >= 0", name="ck_observation_connected"),
        CheckConstraint("rtt_ms IS NULL OR rtt_ms >= 0", name="ck_observation_rtt"),
        CheckConstraint("rtt_jitter_ms IS NULL OR rtt_jitter_ms >= 0", name="ck_observation_jitter"),
        CheckConstraint(
            "loss_ratio IS NULL OR (loss_ratio >= 0 AND loss_ratio <= 1)",
            name="ck_observation_loss",
        ),
        Index("ix_observations_device_captured", "device_id", "captured_at"),
        Index("ix_observations_network_device_captured", "network_id", "device_id", "captured_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    snapshot_batch_id: Mapped[str] = mapped_column(
        ForeignKey("snapshot_batches.id", ondelete="RESTRICT"), nullable=False
    )
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="RESTRICT"), nullable=False)
    network_id: Mapped[str] = mapped_column(ForeignKey("networks.id", ondelete="RESTRICT"), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ip: Mapped[str | None] = mapped_column(String(45))
    reported_name: Mapped[str | None] = mapped_column(String(255))
    band: Mapped[str | None] = mapped_column(String(32))
    link_rate_mbps: Mapped[float | None] = mapped_column(Float)
    rx_rate_mbps: Mapped[float | None] = mapped_column(Float)
    tx_rate_mbps: Mapped[float | None] = mapped_column(Float)
    connected_seconds: Mapped[int | None] = mapped_column(Integer)
    active: Mapped[bool | None] = mapped_column(Boolean)
    rtt_ms: Mapped[float | None] = mapped_column(Float)
    rtt_jitter_ms: Mapped[float | None] = mapped_column(Float)
    loss_ratio: Mapped[float | None] = mapped_column(Float)
    # BSSID -> dBm as heard by the device's own Wi-Fi card (`own_device` networks).
    wifi_scan: Mapped[dict[str, float] | None] = mapped_column(JSON)

    device: Mapped[Device] = relationship(back_populates="observations")
    snapshot_batch: Mapped[SnapshotBatch] = relationship(back_populates="observations")


class Zone(Base):
    __tablename__ = "zones"
    __table_args__ = (
        CheckConstraint("x >= 0 AND x <= 1", name="ck_zone_x"),
        CheckConstraint("y >= 0 AND y <= 1", name="ck_zone_y"),
        CheckConstraint("width > 0 AND width <= 1", name="ck_zone_width"),
        CheckConstraint("height > 0 AND height <= 1", name="ck_zone_height"),
        CheckConstraint("x + width <= 1", name="ck_zone_right"),
        CheckConstraint("y + height <= 1", name="ck_zone_bottom"),
        UniqueConstraint("network_id", "name", name="uq_zone_network_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    network_id: Mapped[str] = mapped_column(ForeignKey("networks.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    width: Mapped[float] = mapped_column(Float, nullable=False)
    height: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class CalibrationSession(Base):
    __tablename__ = "calibration_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'completed', 'cancelled')", name="ck_calibration_status"),
        Index(
            "uq_calibration_active_device",
            "device_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="RESTRICT"), nullable=False)
    zone_id: Mapped[str] = mapped_column(ForeignKey("zones.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    samples: Mapped[list[CalibrationSample]] = relationship(back_populates="session")


class CalibrationSample(Base):
    __tablename__ = "calibration_samples"
    __table_args__ = (
        UniqueConstraint("session_id", "observation_id", name="uq_calibration_session_observation"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("calibration_sessions.id", ondelete="RESTRICT"), nullable=False
    )
    observation_id: Mapped[str] = mapped_column(ForeignKey("observations.id", ondelete="RESTRICT"), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    band: Mapped[str | None] = mapped_column(String(32))
    link_rate_mbps: Mapped[float | None] = mapped_column(Float)
    rx_rate_mbps: Mapped[float | None] = mapped_column(Float)
    tx_rate_mbps: Mapped[float | None] = mapped_column(Float)
    rtt_ms: Mapped[float | None] = mapped_column(Float)
    rtt_jitter_ms: Mapped[float | None] = mapped_column(Float)
    loss_ratio: Mapped[float | None] = mapped_column(Float)
    wifi_scan: Mapped[dict[str, float] | None] = mapped_column(JSON)

    session: Mapped[CalibrationSession] = relationship(back_populates="samples")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'viewer')", name="ck_user_role"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    username: Mapped[str] = mapped_column(String(32), nullable=False)
    normalized_username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sessions: Mapped[list[UserSession]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    user: Mapped[User] = relationship(back_populates="sessions")


class AccessRequest(Base):
    __tablename__ = "access_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'claimed')",
            name="ck_access_request_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    public_code_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    invite: Mapped[AccessInvite | None] = relationship(
        back_populates="access_request",
        cascade="all, delete-orphan",
        uselist=False,
    )


class AccessInvite(Base):
    __tablename__ = "access_invites"
    __table_args__ = (
        CheckConstraint("role IN ('viewer')", name="ck_access_invite_role"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    access_request_id: Mapped[str] = mapped_column(
        ForeignKey("access_requests.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="viewer", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    access_request: Mapped[AccessRequest] = relationship(back_populates="invite")
