"""Scope zones and observations to a network.

Revision ID: 0004_networks
Revises: 0003_probe_metrics
Create Date: 2026-09-30
"""

from collections.abc import Sequence
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0004_networks"
down_revision: str | None = "0003_probe_metrics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LEGACY_NETWORK_NAME = "Dosavadní síť"

_ZONE_CHECKS = (
    ("ck_zone_height", "height > 0 AND height <= 1"),
    ("ck_zone_width", "width > 0 AND width <= 1"),
    ("ck_zone_right", "x + width <= 1"),
    ("ck_zone_x", "x >= 0 AND x <= 1"),
    ("ck_zone_bottom", "y + height <= 1"),
    ("ck_zone_y", "y >= 0 AND y <= 1"),
)


def _zone_columns(*, with_network: bool) -> list[sa.Column]:
    columns = [sa.Column("id", sa.String(length=36), nullable=False)]
    if with_network:
        columns.append(sa.Column("network_id", sa.String(length=36), nullable=False))
    columns += [
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    ]
    return columns


def _zone_constraints(*, with_network: bool) -> list[sa.schema.SchemaItem]:
    items: list[sa.schema.SchemaItem] = [sa.PrimaryKeyConstraint("id")]
    items += [sa.CheckConstraint(expr, name=name) for name, expr in _ZONE_CHECKS]
    if with_network:
        items.append(sa.ForeignKeyConstraint(["network_id"], ["networks.id"], ondelete="RESTRICT"))
        items.append(sa.UniqueConstraint("network_id", "name", name="uq_zone_network_name"))
    else:
        items.append(sa.UniqueConstraint("name"))
    return items


def upgrade() -> None:
    op.create_table(
        "networks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("gateway_mac", sa.String(length=17), nullable=True),
        sa.Column("gateway_ip", sa.String(length=45), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("trusted", sa.Boolean(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("gateway_mac"),
    )

    connection = op.get_bind()
    has_data = bool(
        connection.execute(sa.text("SELECT EXISTS (SELECT 1 FROM observations)")).scalar()
        or connection.execute(sa.text("SELECT EXISTS (SELECT 1 FROM zones)")).scalar()
    )
    # Nothing to adopt on a fresh install, so no legacy network is invented.
    legacy_id = str(uuid4()) if has_data else None
    if legacy_id is not None:
        # The gateway is unknown at migration time; the user binds it explicitly
        # the first time Radar sees a real network. Trusted, because this is
        # data the user already collected on purpose.
        connection.execute(
            sa.text(
                "INSERT INTO networks (id, name, trusted, first_seen_at, last_seen_at) "
                "VALUES (:id, :name, 1, "
                "COALESCE((SELECT MIN(captured_at) FROM observations), CURRENT_TIMESTAMP), "
                "COALESCE((SELECT MAX(captured_at) FROM observations), CURRENT_TIMESTAMP))"
            ),
            {"id": legacy_id, "name": LEGACY_NETWORK_NAME},
        )

    # `zones.name` carries an unnamed UNIQUE constraint, which SQLite cannot drop
    # in place. Rebuild the table explicitly instead of trusting reflection.
    op.create_table(
        "zones_new", *_zone_columns(with_network=True), *_zone_constraints(with_network=True)
    )
    if legacy_id is not None:
        connection.execute(
            sa.text(
                "INSERT INTO zones_new (id, network_id, name, x, y, width, height, created_at) "
                "SELECT id, :network, name, x, y, width, height, created_at FROM zones"
            ),
            {"network": legacy_id},
        )
    op.drop_table("zones")
    op.rename_table("zones_new", "zones")

    with op.batch_alter_table("observations") as batch:
        batch.add_column(sa.Column("network_id", sa.String(length=36), nullable=True))
        batch.create_foreign_key(
            "fk_observations_network", "networks", ["network_id"], ["id"], ondelete="RESTRICT"
        )
    if legacy_id is not None:
        connection.execute(
            sa.text("UPDATE observations SET network_id = :network"), {"network": legacy_id}
        )
    with op.batch_alter_table("observations") as batch:
        batch.alter_column("network_id", existing_type=sa.String(length=36), nullable=False)
    op.create_index(
        "ix_observations_network_device_captured",
        "observations",
        ["network_id", "device_id", "captured_at"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    duplicate = connection.execute(
        sa.text("SELECT name FROM zones GROUP BY name HAVING COUNT(*) > 1 LIMIT 1")
    ).scalar()
    if duplicate is not None:
        # Two networks reuse a room name; a global unique name cannot hold both.
        raise RuntimeError(
            f"Cannot downgrade: zone name {duplicate!r} exists in more than one network."
        )

    op.drop_index("ix_observations_network_device_captured", table_name="observations")
    with op.batch_alter_table("observations") as batch:
        batch.drop_constraint("fk_observations_network", type_="foreignkey")
        batch.drop_column("network_id")

    op.create_table(
        "zones_old", *_zone_columns(with_network=False), *_zone_constraints(with_network=False)
    )
    connection.execute(
        sa.text(
            "INSERT INTO zones_old (id, name, x, y, width, height, created_at) "
            "SELECT id, name, x, y, width, height, created_at FROM zones"
        )
    )
    op.drop_table("zones")
    op.rename_table("zones_old", "zones")
    op.drop_table("networks")
