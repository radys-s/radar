"""Add active probe metrics (round trip, jitter, loss) to observations and samples.

Revision ID: 0003_probe_metrics
Revises: 0002_local_auth
Create Date: 2026-08-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_probe_metrics"
down_revision: str | None = "0002_local_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = ("rtt_ms", "rtt_jitter_ms", "loss_ratio")


def upgrade() -> None:
    for table in ("observations", "calibration_samples"):
        for column in _COLUMNS:
            op.add_column(table, sa.Column(column, sa.Float(), nullable=True))

    # SQLite cannot add a CHECK constraint to an existing table in place, so the
    # batch helper rebuilds the table with the constraint attached.
    with op.batch_alter_table("observations") as batch:
        batch.create_check_constraint("ck_observation_rtt", "rtt_ms IS NULL OR rtt_ms >= 0")
        batch.create_check_constraint(
            "ck_observation_jitter", "rtt_jitter_ms IS NULL OR rtt_jitter_ms >= 0"
        )
        batch.create_check_constraint(
            "ck_observation_loss",
            "loss_ratio IS NULL OR (loss_ratio >= 0 AND loss_ratio <= 1)",
        )


def downgrade() -> None:
    with op.batch_alter_table("observations") as batch:
        batch.drop_constraint("ck_observation_loss", type_="check")
        batch.drop_constraint("ck_observation_jitter", type_="check")
        batch.drop_constraint("ck_observation_rtt", type_="check")

    for table in ("calibration_samples", "observations"):
        for column in reversed(_COLUMNS):
            op.drop_column(table, column)
