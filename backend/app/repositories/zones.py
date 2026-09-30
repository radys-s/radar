from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Zone


class ZoneRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, zone_id: str) -> Zone | None:
        return await self.session.get(Zone, zone_id)

    async def get_by_name(self, network_id: str, name: str) -> Zone | None:
        return await self.session.scalar(
            select(Zone).where(Zone.network_id == network_id, Zone.name == name)
        )

    async def list_all(self, network_id: str) -> list[Zone]:
        result = await self.session.scalars(
            select(Zone).where(Zone.network_id == network_id).order_by(Zone.name.asc())
        )
        return list(result)

    async def create(self, network_id: str, **values) -> Zone:
        zone = Zone(network_id=network_id, **values)
        self.session.add(zone)
        await self.session.flush()
        return zone
