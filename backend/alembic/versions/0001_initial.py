"""Initial device detection and calibration schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-08-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_key", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_key"),
    )
    op.create_table(
        "devices",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("mac", sa.String(length=17), nullable=False),
        sa.Column("reported_name", sa.String(length=255), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mac"),
    )
    op.create_table(
        "zones",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("height > 0 AND height <= 1", name="ck_zone_height"),
        sa.CheckConstraint("width > 0 AND width <= 1", name="ck_zone_width"),
        sa.CheckConstraint("x + width <= 1", name="ck_zone_right"),
        sa.CheckConstraint("x >= 0 AND x <= 1", name="ck_zone_x"),
        sa.CheckConstraint("y + height <= 1", name="ck_zone_bottom"),
        sa.CheckConstraint("y >= 0 AND y <= 1", name="ck_zone_y"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "snapshot_batches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "idempotency_key", name="uq_snapshot_source_idempotency"),
    )
    op.create_table(
        "calibration_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("device_id", sa.String(length=36), nullable=False),
        sa.Column("zone_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('active', 'completed', 'cancelled')", name="ck_calibration_status"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_calibration_active_device",
        "calibration_sessions",
        ["device_id"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "observations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("snapshot_batch_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("device_id", sa.String(length=36), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.Column("reported_name", sa.String(length=255), nullable=True),
        sa.Column("band", sa.String(length=32), nullable=True),
        sa.Column("link_rate_mbps", sa.Float(), nullable=True),
        sa.Column("rx_rate_mbps", sa.Float(), nullable=True),
        sa.Column("tx_rate_mbps", sa.Float(), nullable=True),
        sa.Column("connected_seconds", sa.Integer(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=True),
        sa.CheckConstraint("connected_seconds IS NULL OR connected_seconds >= 0", name="ck_observation_connected"),
        sa.CheckConstraint("link_rate_mbps IS NULL OR link_rate_mbps >= 0", name="ck_observation_link_rate"),
        sa.CheckConstraint("rx_rate_mbps IS NULL OR rx_rate_mbps >= 0", name="ck_observation_rx_rate"),
        sa.CheckConstraint("tx_rate_mbps IS NULL OR tx_rate_mbps >= 0", name="ck_observation_tx_rate"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["snapshot_batch_id"], ["snapshot_batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_batch_id", "device_id", name="uq_observation_batch_device"),
    )
    op.create_index(
        "ix_observations_device_captured",
        "observations",
        ["device_id", "captured_at"],
        unique=False,
    )
    op.create_table(
        "calibration_samples",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("observation_id", sa.String(length=36), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("band", sa.String(length=32), nullable=True),
        sa.Column("link_rate_mbps", sa.Float(), nullable=True),
        sa.Column("rx_rate_mbps", sa.Float(), nullable=True),
        sa.Column("tx_rate_mbps", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["observation_id"], ["observations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["calibration_sessions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "observation_id", name="uq_calibration_session_observation"),
    )


def downgrade() -> None:
    op.drop_table("calibration_samples")
    op.drop_index("ix_observations_device_captured", table_name="observations")
    op.drop_table("observations")
    op.drop_index("uq_calibration_active_device", table_name="calibration_sessions")
    op.drop_table("calibration_sessions")
    op.drop_table("snapshot_batches")
    op.drop_table("zones")
    op.drop_table("devices")
    op.drop_table("sources")

