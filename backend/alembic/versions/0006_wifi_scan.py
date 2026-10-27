"""Networks that are not the user's own, and the Wi-Fi scan of the device itself.

Revision ID: 0006_wifi_scan
Revises: 0005_probe_nodes
Create Date: 2026-10-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_wifi_scan"
down_revision: str | None = "0005_probe_nodes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Every existing network is the user's own LAN; the scan columns stay NULL
    # for everything recorded by pinging.
    with op.batch_alter_table("networks") as batch:
        batch.add_column(
            sa.Column("scope", sa.String(16), nullable=False, server_default="lan")
        )
    with op.batch_alter_table("observations") as batch:
        batch.add_column(sa.Column("wifi_scan", sa.JSON(), nullable=True))
    with op.batch_alter_table("calibration_samples") as batch:
        batch.add_column(sa.Column("wifi_scan", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("calibration_samples") as batch:
        batch.drop_column("wifi_scan")
    with op.batch_alter_table("observations") as batch:
        batch.drop_column("wifi_scan")
    with op.batch_alter_table("networks") as batch:
        batch.drop_column("scope")
