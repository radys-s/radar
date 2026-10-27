"""Background probe loop that keeps link measurements alive.

Runs inside the backend process, so it starts and stops with Radar itself and
needs neither authentication nor an HTTP round trip. Every cycle it first works
out which network the computer is on, and measures only if the user has
confirmed that network is theirs. It then pings the devices seen there and feeds
the results back in as an ordinary snapshot, which means a running calibration
session picks them up through the same path router snapshots already use.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.core.time import ensure_utc, utc_now
from app.events import EventBroker
from app.probe.arp import discover
from app.probe.network import DetectedNetwork, detect_network
from app.probe.ping import PingResult, ping_host
from app.probe.state import ActiveNetwork
from app.probe.wifi import read_wifi_scan
from app.repositories.snapshots import DeviceRepository, SnapshotRepository
from app.schemas.snapshots import (
    ClientObservationInput,
    SnapshotCreate,
    SnapshotSourceInput,
)
from app.services.networks import NetworkService
from app.services.snapshots import SnapshotService

logger = logging.getLogger(__name__)

PROBE_SOURCE_KEY = "radar-local-probe"
PROBE_SOURCE_NAME = "Radar local ICMP probe"


class ProbeAgent:
    def __init__(
        self,
        session_factory: async_sessionmaker,
        events: EventBroker,
        settings: Settings,
        *,
        state: ActiveNetwork | None = None,
        detect: Callable[[], Awaitable[DetectedNetwork | None]] = detect_network,
    ) -> None:
        self._session_factory = session_factory
        self._events = events
        self._settings = settings
        self._state = state if state is not None else ActiveNetwork()
        self._detect = detect
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        settings = self._settings
        if self._task is not None or not (settings.probe_enabled or settings.network_detection_enabled):
            return
        self._task = asyncio.create_task(self._run(), name="radar-probe-agent")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        finally:
            self._task = None

    async def _run(self) -> None:
        while True:
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                # A probe cycle must never take the backend down with it.
                logger.exception("probe cycle failed")
            await asyncio.sleep(self._settings.probe_interval_seconds)

    async def refresh_network(self) -> str | None:
        """Work out which network we are on and publish it to the rest of the app.

        Returns the network's id only when it may be measured. An unrecognised
        network or one the user has not confirmed yields None, and nothing is
        pinged or stored for it.
        """
        detected = await self._detect()
        before = (self._state.network_id, self._state.trusted, self._state.scope)
        if detected is None:
            self._state.network_id = None
            self._state.trusted = False
            self._state.scope = "lan"
        else:
            async with self._session_factory() as session:
                network = await NetworkService(session, self._events).observe(detected)
                self._state.network_id = network.id
                self._state.trusted = network.trusted
                self._state.scope = network.scope
        if before != (self._state.network_id, self._state.trusted, self._state.scope):
            self._events.publish(
                "network.changed",
                {"network_id": self._state.network_id, "trusted": self._state.trusted},
            )
        return self._state.usable_id

    async def targets(self, network_id: str) -> list[tuple[str, str]]:
        """Everything worth pinging on `network_id`: devices already known there,
        plus any neighbour the operating system has seen that Radar has not."""
        horizon = utc_now() - timedelta(seconds=self._settings.stale_after_seconds)
        found: list[tuple[str, str]] = []
        seen: set[str] = set()

        async with self._session_factory() as session:
            devices = await DeviceRepository(session).list_for_network(network_id)
            snapshots = SnapshotRepository(session)
            for device in devices:
                if ensure_utc(device.last_seen_at) < horizon:
                    continue
                observation = await snapshots.latest_for_device(device.id, network_id)
                if observation is not None and observation.ip:
                    found.append((device.mac, observation.ip))
                    seen.add(device.mac)

        if self._settings.probe_discovery_enabled:
            for neighbour in await discover():
                # A device the router already told us about keeps its reported
                # address; discovery only fills in what Radar does not know yet.
                if neighbour.mac not in seen:
                    found.append((neighbour.mac, neighbour.ip))
                    seen.add(neighbour.mac)

        return found

    async def run_once(self) -> int:
        """One full cycle: identify the network, then measure it if trusted."""
        if self._settings.network_detection_enabled:
            network_id = await self.refresh_network()
        else:
            network_id = self._state.usable_id
        if network_id is None or not self._settings.probe_enabled:
            return 0
        if self._state.scope == "own_device":
            return await self.wifi_cycle(network_id)
        return await self.probe_network(network_id)

    async def wifi_cycle(self, network_id: str) -> int:
        """Own-device network: read only this computer's own Wi-Fi view.

        Nothing is pinged and no neighbour is discovered - the network is not the
        user's, so the only thing measured is what this machine's radio hears.
        """
        scan = await read_wifi_scan()
        if scan is None or scan.link is None or scan.link.adapter_mac is None:
            logger.warning(
                "Own Wi-Fi scan unavailable; check that Wi-Fi is connected and Windows location services are on"
            )
            return 0
        link = scan.link
        payload = SnapshotCreate(
            schema_version="1.0",
            idempotency_key=f"probe-{uuid4()}",
            captured_at=utc_now(),
            source=SnapshotSourceInput(
                source_key=PROBE_SOURCE_KEY,
                name=PROBE_SOURCE_NAME,
                kind="local_probe",
            ),
            clients=[
                ClientObservationInput(
                    mac=link.adapter_mac,
                    band=link.band,
                    rx_rate_mbps=link.rx_rate_mbps,
                    tx_rate_mbps=link.tx_rate_mbps,
                    wifi_scan=scan.readings(),
                )
            ],
        )
        async with self._session_factory() as session:
            await SnapshotService(session, self._events).ingest(payload, network_id)
        return 1

    async def probe_network(self, network_id: str) -> int:
        """Probe every reachable target once; returns how many were recorded."""
        targets = await self.targets(network_id)
        if not targets:
            return 0

        limit = asyncio.Semaphore(self._settings.probe_concurrency)

        async def probe(mac: str, ip: str) -> tuple[str, str, PingResult]:
            async with limit:
                return mac, ip, await ping_host(
                    ip,
                    count=self._settings.probe_count,
                    payload_bytes=self._settings.probe_payload_bytes,
                    timeout_ms=self._settings.probe_timeout_ms,
                )

        results = await asyncio.gather(
            *(probe(mac, ip) for mac, ip in targets), return_exceptions=True
        )

        clients: list[ClientObservationInput] = []
        for item in results:
            if isinstance(item, BaseException):
                logger.warning("probe failed: %s", item)
                continue
            mac, ip, result = item
            # An unreachable device says nothing about where it is - it may
            # simply be asleep - so only real replies become observations.
            if not result.reachable:
                continue
            clients.append(
                ClientObservationInput(
                    mac=mac,
                    # Carried through so a device discovered from the ARP cache
                    # records an address instead of reappearing as unknown on
                    # every cycle.
                    ip=ip,
                    rtt_ms=result.rtt_ms,
                    rtt_jitter_ms=result.rtt_jitter_ms,
                    loss_ratio=result.loss_ratio,
                )
            )

        if not clients:
            return 0

        payload = SnapshotCreate(
            schema_version="1.0",
            idempotency_key=f"probe-{uuid4()}",
            captured_at=utc_now(),
            source=SnapshotSourceInput(
                source_key=PROBE_SOURCE_KEY,
                name=PROBE_SOURCE_NAME,
                kind="local_probe",
            ),
            clients=clients,
        )
        async with self._session_factory() as session:
            await SnapshotService(session, self._events).ingest(payload, network_id)
        return len(clients)
