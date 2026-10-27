"""Devices that turned out to be the same hardware behind a rotated MAC address.

Revision ID: 0007_device_merge
Revises: 0006_wifi_scan
Create Date: 2026-10-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_device_merge"
down_revision: str | None = "0006_wifi_scan"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("devices") as batch:
        batch.add_column(sa.Column("merged_into_id", sa.String(36), nullable=True))
        batch.create_foreign_key(
            "fk_devices_merged_into", "devices", ["merged_into_id"], ["id"], ondelete="RESTRICT"
        )


def downgrade() -> None:
    with op.batch_alter_table("devices") as batch:
        batch.drop_constraint("fk_devices_merged_into", type_="foreignkey")
        batch.drop_column("merged_into_id")
