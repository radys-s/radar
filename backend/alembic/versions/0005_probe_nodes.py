"""Let sources be remote probe nodes: a key to authenticate and a home network.

Revision ID: 0005_probe_nodes
Revises: 0004_networks
Create Date: 2026-10-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_probe_nodes"
down_revision: str | None = "0004_networks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Both columns are NULL for every existing source (router extension, local
    # probe); only a registered remote node carries a key hash and a network.
    with op.batch_alter_table("sources") as batch:
        batch.add_column(sa.Column("token_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("network_id", sa.String(36), nullable=True))
        batch.create_foreign_key(
            "fk_sources_network", "networks", ["network_id"], ["id"], ondelete="RESTRICT"
        )
        batch.create_unique_constraint("uq_sources_token_hash", ["token_hash"])


def downgrade() -> None:
    with op.batch_alter_table("sources") as batch:
        batch.drop_constraint("uq_sources_token_hash", type_="unique")
        batch.drop_constraint("fk_sources_network", type_="foreignkey")
        batch.drop_column("network_id")
        batch.drop_column("token_hash")
