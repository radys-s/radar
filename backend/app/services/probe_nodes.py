from __future__ import annotations

import secrets

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError, ConflictError
from app.core.security import hash_bearer_token, new_bearer_token
from app.db.models import Source
from app.repositories.snapshots import SnapshotRepository, SourceRepository
from app.schemas.probe_nodes import (
    ProbeNodeCreated,
    ProbeNodeRead,
    ProbeTarget,
    ProbeTargets,
)

REMOTE_PROBE_KIND = "remote_probe"


class ProbeNodeService:
    """Second (and further) measuring points that report over HTTP.

    A node proves itself with a key shown once at registration. It belongs to
    the network it was registered on, so a node carried to another network can
    never feed measurements into this one.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.sources = SourceRepository(session)
        self.snapshots = SnapshotRepository(session)

    async def create(self, name: str, network_id: str) -> ProbeNodeCreated:
        key = new_bearer_token()
        source = await self.sources.create(
            source_key=f"node-{secrets.token_hex(4)}",
            name=name,
            kind=REMOTE_PROBE_KIND,
            token_hash=hash_bearer_token(key),
            network_id=network_id,
        )
        return ProbeNodeCreated(
            id=source.id,
            name=source.name,
            source_key=source.source_key,
            network_id=source.network_id,
            created_at=source.created_at,
            last_seen_at=None,
            key=key,
        )

    async def list_nodes(self) -> list[ProbeNodeRead]:
        return [
            ProbeNodeRead(
                id=source.id,
                name=source.name,
                source_key=source.source_key,
                network_id=source.network_id,
                created_at=source.created_at,
                last_seen_at=last_seen_at,
            )
            for source, last_seen_at in await self.sources.list_remote_probes()
        ]

    async def authenticate(self, key: str | None, network_id: str) -> Source:
        """The node behind `key`, if it may report to `network_id` right now."""
        source = await self.sources.get_by_token_hash(hash_bearer_token(key)) if key else None
        if source is None or source.kind != REMOTE_PROBE_KIND:
            raise AuthenticationError("unknown or missing probe key")
        if source.network_id != network_id:
            raise ConflictError("this probe node is registered on a different network")
        return source

    async def targets(self, network_id: str) -> ProbeTargets:
        return ProbeTargets(
            targets=[
                ProbeTarget(mac=mac, ip=ip)
                for mac, ip in await self.snapshots.latest_addresses(network_id)
            ]
        )
