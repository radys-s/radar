from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Network, Observation, Zone


class NetworkRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, network_id: str) -> Network | None:
        return await self.session.get(Network, network_id)

    async def get_by_gateway(self, gateway_mac: str) -> Network | None:
        return await self.session.scalar(select(Network).where(Network.gateway_mac == gateway_mac))

    async def get_legacy(self) -> Network | None:
        return await self.session.scalar(select(Network).where(Network.gateway_mac.is_(None)))

    async def list_all(self) -> list[Network]:
        result = await self.session.scalars(select(Network).order_by(Network.last_seen_at.desc()))
        return list(result)

    async def create(self, **values) -> Network:
        network = Network(**values)
        self.session.add(network)
        await self.session.flush()
        return network

    async def move_data(self, *, source_id: str, target_id: str) -> None:
        """Re-assign everything recorded under one network to another."""
        await self.session.execute(
            update(Zone).where(Zone.network_id == source_id).values(network_id=target_id)
        )
        await self.session.execute(
            update(Observation).where(Observation.network_id == source_id).values(network_id=target_id)
        )

    async def delete(self, network: Network) -> None:
        await self.session.delete(network)
        await self.session.flush()
