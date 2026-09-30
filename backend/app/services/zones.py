from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.repositories.zones import ZoneRepository
from app.schemas.zones import ZoneCreate, ZoneRead


class ZoneService:
    def __init__(self, session: AsyncSession, network_id: str) -> None:
        self.session = session
        self.network_id = network_id
        self.zones = ZoneRepository(session)

    async def list_zones(self) -> list[ZoneRead]:
        return [ZoneRead.model_validate(zone) for zone in await self.zones.list_all(self.network_id)]

    async def create(self, payload: ZoneCreate) -> ZoneRead:
        if await self.zones.get_by_name(self.network_id, payload.name) is not None:
            raise ConflictError("zone name already exists")
        zone = await self.zones.create(
            self.network_id, **payload.model_dump(exclude={"schema_version"})
        )
        await self.session.commit()
        return ZoneRead.model_validate(zone)
