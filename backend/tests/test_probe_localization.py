"""Active probing has to earn its place: it must localize on its own.

The point of pinging is not only to keep the negotiated rate awake. Round trip,
jitter and loss react to what the path goes through - walls, distance, a body in
the way - so they carry information the rate does not. These tests hold the
system to that claim by making the rates identical between two rooms and letting
only latency differ.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.probe.agent import ProbeAgent
from app.core.config import Settings
from tests.test_api import snapshot_payload


async def _two_zones(api_client):
    zone_ids = []
    for name, x in (("Pracovna", 0.0), ("Loznice", 0.5)):
        response = await api_client.post(
            "/api/v1/zones",
            json={"schema_version": "1.0", "name": name, "x": x, "y": 0.0,
                  "width": 0.5, "height": 1.0},
        )
        assert response.status_code == 201, response.text
        zone_ids.append(response.json()["id"])
    return zone_ids


@pytest.mark.asyncio
async def test_latency_alone_separates_two_zones(api_client) -> None:
    """Identical link rates in both rooms; only the round trip differs."""
    now = datetime.now(UTC)
    await api_client.post("/api/v1/snapshots", json=snapshot_payload(
        key="seed", captured_at=now - timedelta(seconds=400)))
    device_id = (await api_client.get("/api/v1/devices")).json()[0]["id"]
    zone_ids = await _two_zones(api_client)

    sequence = 0
    # Same band and same rates everywhere - the fingerprint cannot use them.
    for zone_id, rtt, ago in ((zone_ids[0], 3.0, 380), (zone_ids[1], 48.0, 300)):
        for repeat in range(2):
            started = await api_client.post(
                "/api/v1/calibrations/sessions",
                json={"schema_version": "1.0", "device_id": device_id, "zone_id": zone_id},
            )
            assert started.status_code == 201, started.text
            session_id = started.json()["id"]
            for offset in range(4):
                sequence += 1
                response = await api_client.post("/api/v1/snapshots", json=snapshot_payload(
                    key=f"cal-{sequence}",
                    captured_at=now - timedelta(seconds=ago - repeat * 30 - offset),
                    band="5_ghz", link=500, rx=450, tx=400,
                    rtt_ms=rtt + offset, rtt_jitter_ms=1.0, loss_ratio=0.0,
                ))
                assert response.status_code == 201, response.text
            stopped = await api_client.post(f"/api/v1/calibrations/sessions/{session_id}/stop")
            assert stopped.status_code == 200, stopped.text

    # Live series that looks like the far room by latency only.
    for index, ago in enumerate((60, 40, 20, 1)):
        await api_client.post("/api/v1/snapshots", json=snapshot_payload(
            key=f"live-{index}", captured_at=now - timedelta(seconds=ago),
            band="5_ghz", link=500, rx=450, tx=400,
            rtt_ms=49.0 + index, rtt_jitter_ms=1.0, loss_ratio=0.0))

    estimate = (await api_client.get(f"/api/v1/locations/{device_id}")).json()
    assert estimate["state"] == "located", estimate
    assert estimate["zone"]["id"] == zone_ids[1], (
        "latency alone should have placed the device in the high-round-trip zone"
    )


@pytest.mark.asyncio
async def test_estimate_reports_relative_proximity(api_client) -> None:
    now = datetime.now(UTC)
    for index in range(12):
        await api_client.post("/api/v1/snapshots", json=snapshot_payload(
            key=f"hist-{index}", captured_at=now - timedelta(seconds=600 - index * 40),
            link=100 + index * 40, rx=90 + index * 40, tx=80 + index * 40,
            rtt_ms=60.0 - index * 4))

    device_id = (await api_client.get("/api/v1/devices")).json()[0]["id"]
    estimate = (await api_client.get(f"/api/v1/locations/{device_id}")).json()

    assert estimate["proximity"] is not None
    assert 0 <= estimate["proximity"] <= 100
    assert estimate["proximity_basis"] in {"link_rate", "rtt", "link_rate+rtt"}


@pytest.mark.asyncio
async def test_probe_only_snapshots_are_usable_for_calibration(api_client) -> None:
    """A ping carries no link rate, and must still count as a real sample."""
    now = datetime.now(UTC)
    await api_client.post("/api/v1/snapshots", json=snapshot_payload(
        key="seed", captured_at=now - timedelta(seconds=200)))
    device_id = (await api_client.get("/api/v1/devices")).json()[0]["id"]
    zone_ids = await _two_zones(api_client)

    started = await api_client.post(
        "/api/v1/calibrations/sessions",
        json={"schema_version": "1.0", "device_id": device_id, "zone_id": zone_ids[0]},
    )
    session_id = started.json()["id"]
    for offset in range(4):
        response = await api_client.post("/api/v1/snapshots", json=snapshot_payload(
            key=f"probe-{offset}",
            captured_at=now - timedelta(seconds=100 - offset),
            band=None, link=None, rx=None, tx=None,
            rtt_ms=12.0 + offset, rtt_jitter_ms=2.0, loss_ratio=0.0,
            kind="local_probe", source_key="radar-local-probe",
        ))
        assert response.status_code == 201, response.text

    stopped = await api_client.post(f"/api/v1/calibrations/sessions/{session_id}/stop")
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["usable_sample_count"] == 4


@pytest.mark.asyncio
async def test_agent_skips_devices_without_a_known_address(test_app) -> None:
    """Nothing to ping means nothing recorded - not a crash, not a fake row.

    Discovery is off here so the assertion is about the database path only; with
    it on the agent would legitimately find the real network it is running on.
    """
    agent = ProbeAgent(
        test_app.state.session_factory,
        test_app.state.events,
        Settings(probe_enabled=True, probe_discovery_enabled=False),
    )
    network_id = test_app.state.test_network_id
    assert await agent.targets(network_id) == []
    assert await agent.probe_network(network_id) == 0


@pytest.mark.asyncio
async def test_agent_adds_neighbours_the_database_does_not_know(test_app, monkeypatch) -> None:
    """Discovery is what lets Radar see a network before anyone sends a snapshot."""
    from app.probe import agent as agent_module
    from app.probe.arp import Neighbour

    async def fake_discover(**_kwargs):
        return (
            Neighbour(mac="aa:bb:cc:dd:ee:01", ip="192.168.1.21"),
            Neighbour(mac="aa:bb:cc:dd:ee:02", ip="192.168.1.111"),
        )

    monkeypatch.setattr(agent_module, "discover", fake_discover)
    agent = ProbeAgent(
        test_app.state.session_factory,
        test_app.state.events,
        Settings(probe_enabled=True, probe_discovery_enabled=True),
    )
    assert await agent.targets(test_app.state.test_network_id) == [
        ("aa:bb:cc:dd:ee:01", "192.168.1.21"),
        ("aa:bb:cc:dd:ee:02", "192.168.1.111"),
    ]


@pytest.mark.asyncio
async def test_a_known_device_keeps_its_reported_address(api_client, test_app, monkeypatch) -> None:
    """Discovery fills gaps; it must not duplicate or override what Radar knows."""
    from app.probe import agent as agent_module
    from app.probe.arp import Neighbour

    now = datetime.now(UTC)
    await api_client.post("/api/v1/snapshots", json=snapshot_payload(
        key="known", captured_at=now, mac="AA-BB-CC-DD-EE-FF", ip="192.168.1.20"))

    async def fake_discover(**_kwargs):
        return (Neighbour(mac="aa:bb:cc:dd:ee:ff", ip="192.168.1.99"),)

    monkeypatch.setattr(agent_module, "discover", fake_discover)
    agent = ProbeAgent(
        test_app.state.session_factory,
        test_app.state.events,
        Settings(probe_enabled=True, probe_discovery_enabled=True, stale_after_seconds=3600),
    )
    assert await agent.targets(test_app.state.test_network_id) == [
        ("aa:bb:cc:dd:ee:ff", "192.168.1.20")
    ]
