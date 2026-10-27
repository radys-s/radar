from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.time import utc_now
from app.db.models import Network
from app.events import EventBroker
from app.probe.network import DetectedNetwork
from app.repositories.networks import NetworkRepository
from app.schemas.networks import ActiveNetworkRead, NetworkRead


class NetworkService:
    def __init__(self, session: AsyncSession, events: EventBroker) -> None:
        self.session = session
        self.events = events
        self.networks = NetworkRepository(session)

    async def observe(self, detected: DetectedNetwork) -> Network:
        """Record that this computer is on `detected`, creating the network the
        first time. A new network starts untrusted: nothing is measured on it
        until the user says it is theirs."""
        network = await self.networks.get_by_gateway(detected.gateway_mac)
        now = utc_now()
        if network is None:
            network = await self.networks.create(
                gateway_mac=detected.gateway_mac,
                gateway_ip=detected.gateway_ip,
                name=f"Síť {detected.gateway_ip}",
                trusted=False,
                first_seen_at=now,
                last_seen_at=now,
            )
            await self.session.commit()
            self.events.publish("network.changed", {"network_id": network.id, "trusted": False})
            return network

        network.last_seen_at = now
        network.gateway_ip = detected.gateway_ip
        await self.session.commit()
        return network

    async def trust(
        self, network_id: str, *, adopt_legacy: bool, scope: str = "lan"
    ) -> Network:
        network = await self.networks.get(network_id)
        if network is None:
            raise NotFoundError("network not found")
        if network.trusted and network.scope != scope:
            # A repeated confirmation must not silently switch what Radar measures here.
            raise ConflictError("network is already confirmed with a different scope")

        if adopt_legacy:
            if scope == "own_device":
                # Earlier data was measured on a LAN; it cannot belong to an own-device network.
                raise ConflictError("earlier data cannot be assigned to an own-device network")
            if network.trusted:
                # Zones may already exist here; merging two sets of rooms by name
                # is a decision this endpoint must not make silently.
                raise ConflictError("only a network that is not yet trusted can adopt earlier data")
            legacy = await self.networks.get_legacy()
            if legacy is None or legacy.id == network.id:
                raise ConflictError("there is no earlier data to assign to this network")
            await self.networks.move_data(source_id=legacy.id, target_id=network.id)
            await self.networks.delete(legacy)

        network.trusted = True
        network.scope = scope
        await self.session.commit()
        self.events.publish("network.changed", {"network_id": network.id, "trusted": True})
        return network

    async def rename(self, network_id: str, name: str) -> Network:
        network = await self.networks.get(network_id)
        if network is None:
            raise NotFoundError("network not found")
        network.name = name
        await self.session.commit()
        return network

    async def list_networks(self) -> list[NetworkRead]:
        return [NetworkRead.model_validate(item) for item in await self.networks.list_all()]

    async def active(self, network_id: str | None) -> ActiveNetworkRead:
        network = await self.networks.get(network_id) if network_id else None
        return ActiveNetworkRead(
            network=NetworkRead.model_validate(network) if network else None,
            legacy_available=await self.networks.get_legacy() is not None,
        )
