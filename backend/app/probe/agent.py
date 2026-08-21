"""Background probe loop that keeps link measurements alive.

Runs inside the backend process, so it starts and stops with Radar itself and
needs neither authentication nor an HTTP round trip. Every cycle it pings the
devices the router has recently reported and feeds the results back in as an
ordinary snapshot, which means a running calibration session picks them up
through the same path router snapshots already use.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.core.time import ensure_utc, utc_now
from app.events import EventBroker
from app.probe.arp import discover
from app.probe.ping import PingResult, ping_host
from app.repositories.snapshots import DeviceRepository, SnapshotRepository
from app.schemas.snapshots import (
    ClientObservationInput,
    SnapshotCreate,
    SnapshotSourceInput,
)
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
    ) -> None:
        self._session_factory = session_factory
        self._events = events
        self._settings = settings
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if not self._settings.probe_enabled or self._task is not None:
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

    async def targets(self) -> list[tuple[str, str]]:
        """Everything worth pinging: devices already known to Radar, plus any
        neighbour the operating system has seen that Radar has not."""
        horizon = utc_now() - timedelta(seconds=self._settings.stale_after_seconds)
        found: list[tuple[str, str]] = []
        seen: set[str] = set()

        async with self._session_factory() as session:
            devices = await DeviceRepository(session).list_all()
            snapshots = SnapshotRepository(session)
            for device in devices:
                if ensure_utc(device.last_seen_at) < horizon:
                    continue
                observation = await snapshots.latest_for_device(device.id)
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
        """Probe every reachable target once; returns how many were recorded."""
        targets = await self.targets()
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
            await SnapshotService(session, self._events).ingest(payload)
        return len(clients)
