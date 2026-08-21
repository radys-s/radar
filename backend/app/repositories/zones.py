from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Zone


class ZoneRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, zone_id: str) -> Zone | None:
        return await self.session.get(Zone, zone_id)

    async def get_by_name(self, name: str) -> Zone | None:
        return await self.session.scalar(select(Zone).where(Zone.name == name))

    async def list_all(self) -> list[Zone]:
        result = await self.session.scalars(select(Zone).order_by(Zone.name.asc()))
        return list(result)

    async def create(self, **values) -> Zone:
        zone = Zone(**values)
        self.session.add(zone)
        await self.session.flush()
        return zone

