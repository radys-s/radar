"""Radar only measures, stores and shows data for a network the user confirmed.

Rooms and calibrations from one network must never leak into another, and a
network Radar has never seen must stay untouched until the user says it is theirs.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.db.models import Network, Observation, Zone
from app.probe import agent as agent_module
from app.probe.agent import ProbeAgent
from app.probe.network import DetectedNetwork
from tests.test_api import snapshot_payload

API = "/api/v1"
HOME = DetectedNetwork(gateway_mac="aa:bb:cc:00:00:01", gateway_ip="192.168.1.1")
CAFE = DetectedNetwork(gateway_mac="de:ad:be:ef:00:02", gateway_ip="10.90.0.1")


def _agent(test_app, detected, *, discovery: bool = False):
    async def detect():
        return detected

    return ProbeAgent(
        test_app.state.session_factory,
        test_app.state.events,
        Settings(
            probe_enabled=True,
            probe_discovery_enabled=discovery,
            stale_after_seconds=3600,
        ),
        state=test_app.state.active_network,
        detect=detect,
    )


async def _add_network(test_app, *, mac, name, trusted=True, gateway_ip="192.168.9.1") -> str:
    async with test_app.state.session_factory() as session:
        network = Network(gateway_mac=mac, gateway_ip=gateway_ip, name=name, trusted=trusted)
        session.add(network)
        await session.commit()
        return network.id


def _switch(test_app, network_id: str, *, trusted: bool = True) -> None:
    test_app.state.active_network.network_id = network_id
    test_app.state.active_network.trusted = trusted


async def _count(test_app, model) -> int:
    async with test_app.state.session_factory() as session:
        return int(await session.scalar(select(func.count()).select_from(model)) or 0)


async def _zone(api_client, name="Pracovna") -> str:
    response = await api_client.post(
        f"{API}/zones",
        json={"schema_version": "1.0", "name": name, "x": 0, "y": 0, "width": 0.5, "height": 1},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _post_snapshot(api_client, key, at=None, **extra):
    return await api_client.post(
        f"{API}/snapshots",
        json=snapshot_payload(key=key, captured_at=at or datetime.now(UTC), **extra),
    )


# --- the consent gate ----------------------------------------------------------


@pytest.mark.asyncio
async def test_unknown_network_is_recorded_untrusted_and_left_alone(test_app, monkeypatch) -> None:
    """The whole point of the gate: no ping and no stored row on a network the
    user has not confirmed."""
    pinged: list[str] = []

    async def spy(host, **_):
        pinged.append(host)
        raise AssertionError("an untrusted network must not be probed")

    monkeypatch.setattr(agent_module, "ping_host", spy)

    assert await _agent(test_app, CAFE, discovery=True).run_once() == 0
    assert pinged == []
    assert await _count(test_app, Observation) == 0

    state = test_app.state.active_network
    assert state.trusted is False
    assert state.usable_id is None
    async with test_app.state.session_factory() as session:
        row = await session.scalar(select(Network).where(Network.gateway_mac == CAFE.gateway_mac))
    assert row is not None and row.trusted is False
    assert row.name == "Síť 10.90.0.1"


@pytest.mark.asyncio
async def test_untrusted_network_serves_no_data_and_refuses_writes(api_client, test_app) -> None:
    await _post_snapshot(api_client, "home")
    await _agent(test_app, CAFE).refresh_network()

    for path in ("devices", "zones", "locations", "calibrations/sessions"):
        response = await api_client.get(f"{API}/{path}")
        assert response.status_code == 200 and response.json() == [], path

    refused = await _post_snapshot(api_client, "cafe")
    assert refused.status_code == 409
    assert "trusted network" in refused.json()["detail"]
    zone = await api_client.post(
        f"{API}/zones",
        json={"schema_version": "1.0", "name": "X", "x": 0, "y": 0, "width": 1, "height": 1},
    )
    assert zone.status_code == 409


@pytest.mark.asyncio
async def test_trusting_takes_effect_immediately(api_client, test_app) -> None:
    await _agent(test_app, CAFE).refresh_network()
    active = (await api_client.get(f"{API}/networks/active")).json()
    assert active["network"]["trusted"] is False

    trusted = await api_client.post(
        f"{API}/networks/{active['network']['id']}/trust",
        json={"schema_version": "1.0", "adopt_legacy": False},
    )
    assert trusted.status_code == 200 and trusted.json()["trusted"] is True
    assert test_app.state.active_network.usable_id == active["network"]["id"]
    assert (await _post_snapshot(api_client, "now-ok")).status_code == 201


@pytest.mark.asyncio
async def test_an_undetectable_network_is_not_measured(test_app) -> None:
    agent = _agent(test_app, None)
    assert await agent.run_once() == 0
    assert test_app.state.active_network.network_id is None


@pytest.mark.asyncio
async def test_only_an_admin_can_trust_a_network(anonymous_api_client, test_app) -> None:
    network_id = await _add_network(test_app, mac="de:ad:be:ef:00:09", name="x", trusted=False)
    response = await anonymous_api_client.post(
        f"{API}/networks/{network_id}/trust", json={"schema_version": "1.0"}
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_network_change_is_announced(test_app) -> None:
    queue = test_app.state.events.subscribe()
    await _agent(test_app, CAFE).refresh_network()
    kinds = []
    while not queue.empty():
        kinds.append(queue.get_nowait()["type"])
    assert "network.changed" in kinds


# --- isolation between networks -------------------------------------------------


@pytest.mark.asyncio
async def test_devices_and_zones_of_another_network_are_invisible(api_client, test_app) -> None:
    home = test_app.state.test_network_id
    await _post_snapshot(api_client, "h1")
    await _zone(api_client, "Kuchyně")
    assert len((await api_client.get(f"{API}/devices")).json()) == 1

    other = await _add_network(test_app, mac="de:ad:be:ef:00:03", name="Práce")
    _switch(test_app, other)
    assert (await api_client.get(f"{API}/devices")).json() == []
    assert (await api_client.get(f"{API}/zones")).json() == []

    # The same room name is fine in another network.
    await _zone(api_client, "Kuchyně")
    assert len((await api_client.get(f"{API}/zones")).json()) == 1

    _switch(test_app, home)
    assert len((await api_client.get(f"{API}/zones")).json()) == 1
    assert await _count(test_app, Zone) == 2


@pytest.mark.asyncio
async def test_a_device_is_only_as_fresh_as_its_sightings_on_this_network(
    api_client, test_app
) -> None:
    """A phone seen at home a minute ago is not present at work because it was
    seen there two hours ago - freshness is per network."""
    home = test_app.state.test_network_id
    work = await _add_network(test_app, mac="de:ad:be:ef:00:04", name="Práce")
    two_hours_ago = datetime.now(UTC) - timedelta(hours=2)

    _switch(test_app, work)
    await _post_snapshot(api_client, "w", two_hours_ago)
    _switch(test_app, home)
    await _post_snapshot(api_client, "h")

    _switch(test_app, work)
    (device,) = (await api_client.get(f"{API}/devices")).json()
    seen = datetime.fromisoformat(device["last_seen_at"].replace("Z", "+00:00"))
    assert abs(seen - two_hours_ago) < timedelta(seconds=5)
    assert device["active"] is False


@pytest.mark.asyncio
async def test_calibration_and_zones_do_not_cross_networks(api_client, test_app) -> None:
    home = test_app.state.test_network_id
    await _post_snapshot(api_client, "seed")
    device_id = (await api_client.get(f"{API}/devices")).json()[0]["id"]
    home_zone = await _zone(api_client)

    other = await _add_network(test_app, mac="de:ad:be:ef:00:05", name="Chata")
    _switch(test_app, other)
    await _post_snapshot(api_client, "seed2")

    # A zone from the home network cannot be calibrated against from another one.
    cross = await api_client.post(
        f"{API}/calibrations/sessions",
        json={"schema_version": "1.0", "device_id": device_id, "zone_id": home_zone},
    )
    assert cross.status_code == 404

    _switch(test_app, home)
    ok = await api_client.post(
        f"{API}/calibrations/sessions",
        json={"schema_version": "1.0", "device_id": device_id, "zone_id": home_zone},
    )
    assert ok.status_code == 201
    _switch(test_app, other)
    assert (await api_client.get(f"{API}/calibrations/sessions")).json() == []


@pytest.mark.asyncio
async def test_a_running_session_takes_no_samples_from_another_network(
    api_client, test_app
) -> None:
    home = test_app.state.test_network_id
    await _post_snapshot(api_client, "seed")
    device_id = (await api_client.get(f"{API}/devices")).json()[0]["id"]
    zone_id = await _zone(api_client)
    started = await api_client.post(
        f"{API}/calibrations/sessions",
        json={"schema_version": "1.0", "device_id": device_id, "zone_id": zone_id},
    )
    session_id = started.json()["id"]

    other = await _add_network(test_app, mac="de:ad:be:ef:00:06", name="Chata")
    _switch(test_app, other)
    await _post_snapshot(api_client, "away")

    _switch(test_app, home)
    (session,) = (await api_client.get(f"{API}/calibrations/sessions")).json()
    assert session["id"] == session_id
    assert session["sample_count"] == 0, "a measurement from another network became a sample"


# --- adopting data recorded before networks existed -----------------------------


async def _make_legacy_with_data(api_client, test_app) -> str:
    legacy = await _add_network(test_app, mac=None, name="Dosavadní síť")
    _switch(test_app, legacy)
    await _post_snapshot(api_client, "old")
    await _zone(api_client, "Obývák")
    return legacy


@pytest.mark.asyncio
async def test_legacy_data_is_adopted_only_on_request(api_client, test_app) -> None:
    legacy = await _make_legacy_with_data(api_client, test_app)

    await _agent(test_app, CAFE).refresh_network()
    active = (await api_client.get(f"{API}/networks/active")).json()
    assert active["legacy_available"] is True
    assert (await api_client.get(f"{API}/zones")).json() == []

    adopted = await api_client.post(
        f"{API}/networks/{active['network']['id']}/trust",
        json={"schema_version": "1.0", "adopt_legacy": True},
    )
    assert adopted.status_code == 200

    assert [z["name"] for z in (await api_client.get(f"{API}/zones")).json()] == ["Obývák"]
    assert len((await api_client.get(f"{API}/devices")).json()) == 1
    networks = (await api_client.get(f"{API}/networks")).json()
    assert legacy not in [n["id"] for n in networks]
    assert (await api_client.get(f"{API}/networks/active")).json()["legacy_available"] is False


@pytest.mark.asyncio
async def test_trusting_without_adopting_leaves_legacy_data_where_it_is(
    api_client, test_app
) -> None:
    legacy = await _make_legacy_with_data(api_client, test_app)
    await _agent(test_app, CAFE).refresh_network()
    network_id = (await api_client.get(f"{API}/networks/active")).json()["network"]["id"]

    await api_client.post(
        f"{API}/networks/{network_id}/trust",
        json={"schema_version": "1.0", "adopt_legacy": False},
    )
    assert (await api_client.get(f"{API}/zones")).json() == []
    assert legacy in [n["id"] for n in (await api_client.get(f"{API}/networks")).json()]


@pytest.mark.asyncio
async def test_adopting_needs_legacy_data_and_an_untrusted_target(api_client, test_app) -> None:
    await _agent(test_app, CAFE).refresh_network()
    network_id = (await api_client.get(f"{API}/networks/active")).json()["network"]["id"]

    nothing_to_adopt = await api_client.post(
        f"{API}/networks/{network_id}/trust",
        json={"schema_version": "1.0", "adopt_legacy": True},
    )
    assert nothing_to_adopt.status_code == 409

    await _add_network(test_app, mac=None, name="Dosavadní síť")
    home = test_app.state.test_network_id
    already_trusted = await api_client.post(
        f"{API}/networks/{home}/trust",
        json={"schema_version": "1.0", "adopt_legacy": True},
    )
    assert already_trusted.status_code == 409


@pytest.mark.asyncio
async def test_network_can_be_renamed(api_client, test_app) -> None:
    network_id = test_app.state.test_network_id
    response = await api_client.post(
        f"{API}/networks/{network_id}/rename",
        json={"schema_version": "1.0", "name": "  Domov  "},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Domov"
    blank = await api_client.post(
        f"{API}/networks/{network_id}/rename",
        json={"schema_version": "1.0", "name": "   "},
    )
    assert blank.status_code == 422


@pytest.mark.asyncio
async def test_probing_a_trusted_network_records_its_observations(test_app, monkeypatch) -> None:
    from app.probe.arp import Neighbour
    from app.probe.ping import PingResult

    async def fake_ping(host, **_):
        return PingResult(host=host, sent=5, received=5, rtt_ms=4.0, rtt_jitter_ms=0.5, loss_ratio=0.0)

    async def fake_discover(**_):
        return (Neighbour(mac="aa:bb:cc:dd:ee:01", ip="192.168.1.21"),)

    monkeypatch.setattr(agent_module, "ping_host", fake_ping)
    monkeypatch.setattr(agent_module, "discover", fake_discover)

    # The fixture's network has the same gateway the agent will "detect".
    assert await _agent(test_app, HOME, discovery=True).run_once() == 1
    async with test_app.state.session_factory() as session:
        network_ids = set(await session.scalars(select(Observation.network_id)))
    assert network_ids == {test_app.state.test_network_id}


@pytest.mark.asyncio
async def test_switching_probing_off_still_identifies_the_network(test_app, monkeypatch) -> None:
    async def forbidden(*_, **__):
        raise AssertionError("probing is off, nothing may be pinged")

    monkeypatch.setattr(agent_module, "ping_host", forbidden)

    async def detect():
        return CAFE

    agent = ProbeAgent(
        test_app.state.session_factory,
        test_app.state.events,
        Settings(probe_enabled=False, network_detection_enabled=True),
        state=test_app.state.active_network,
        detect=detect,
    )
    assert await agent.run_once() == 0
    assert test_app.state.active_network.network_id is not None
    assert test_app.state.active_network.trusted is False
