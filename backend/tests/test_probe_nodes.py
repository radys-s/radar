from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.test_api import snapshot_payload


async def register(api_client, name: str = "Pokoj Pi") -> dict:
    response = await api_client.post(
        "/api/v1/probe-nodes", json={"schema_version": "1.0", "name": name}
    )
    assert response.status_code == 201, response.text
    return response.json()


def node_payload(node: dict, *, key: str, captured_at: datetime | None = None, **overrides) -> dict:
    payload = snapshot_payload(
        key=key,
        captured_at=captured_at or datetime.now(UTC),
        kind="remote_probe",
        source_key=node["source_key"],
        rtt_ms=12.0,
        rtt_jitter_ms=2.0,
        loss_ratio=0.0,
        **overrides,
    )
    return payload


@pytest.mark.asyncio
async def test_registration_shows_key_once_and_lists_without_it(api_client) -> None:
    node = await register(api_client)

    assert node["key"]
    assert node["source_key"].startswith("node-")
    listed = (await api_client.get("/api/v1/probe-nodes")).json()
    assert [item["id"] for item in listed] == [node["id"]]
    assert "key" not in listed[0]
    assert listed[0]["last_seen_at"] is None


@pytest.mark.asyncio
async def test_registration_needs_admin_session(anonymous_api_client) -> None:
    response = await anonymous_api_client.post(
        "/api/v1/probe-nodes", json={"schema_version": "1.0", "name": "x"}
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_snapshot_without_valid_key_is_rejected(api_client, anonymous_api_client) -> None:
    node = await register(api_client)
    payload = node_payload(node, key="b1")

    missing = await anonymous_api_client.post("/api/v1/snapshots", json=payload)
    wrong = await anonymous_api_client.post(
        "/api/v1/snapshots", json=payload, headers={"X-Probe-Key": "not-the-key"}
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401


@pytest.mark.asyncio
async def test_unregistered_remote_probe_cannot_create_itself(anonymous_api_client) -> None:
    payload = snapshot_payload(
        key="b1",
        captured_at=datetime.now(UTC),
        kind="remote_probe",
        source_key="node-sneaky",
    )
    response = await anonymous_api_client.post("/api/v1/snapshots", json=payload)
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_key_cannot_report_as_another_source(api_client, anonymous_api_client) -> None:
    node = await register(api_client)
    other = await register(api_client, "Druhy")
    payload = node_payload(other, key="b1")

    response = await anonymous_api_client.post(
        "/api/v1/snapshots", json=payload, headers={"X-Probe-Key": node["key"]}
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_valid_key_ingests_with_server_time_and_only_probe_fields(
    api_client, anonymous_api_client
) -> None:
    node = await register(api_client)
    claimed = datetime.now(UTC) - timedelta(days=3)
    payload = node_payload(node, key="b1", captured_at=claimed)

    response = await anonymous_api_client.post(
        "/api/v1/snapshots", json=payload, headers={"X-Probe-Key": node["key"]}
    )

    assert response.status_code == 201, response.text
    stamped = datetime.fromisoformat(response.json()["captured_at"].replace("Z", "+00:00"))
    assert abs(datetime.now(UTC) - stamped) < timedelta(minutes=1)

    devices = (await api_client.get("/api/v1/devices")).json()
    history = (await api_client.get(f"/api/v1/devices/{devices[0]['id']}/history")).json()
    sample = history["observations"][0]
    assert sample["rtt_ms"] == 12.0
    assert sample["band"] is None
    assert sample["rx_rate_mbps"] is None
    listed = (await api_client.get("/api/v1/probe-nodes")).json()
    assert listed[0]["last_seen_at"] is not None


@pytest.mark.asyncio
async def test_remote_probe_batch_is_idempotent(api_client, anonymous_api_client) -> None:
    node = await register(api_client)
    payload = node_payload(node, key="same")
    headers = {"X-Probe-Key": node["key"]}

    first = await anonymous_api_client.post("/api/v1/snapshots", json=payload, headers=headers)
    second = await anonymous_api_client.post("/api/v1/snapshots", json=payload, headers=headers)

    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True


@pytest.mark.asyncio
async def test_node_from_another_network_is_refused(
    api_client, anonymous_api_client, test_app
) -> None:
    from app.db.models import Network

    node = await register(api_client)
    async with test_app.state.session_factory() as session:
        other = Network(
            gateway_mac="aa:bb:cc:00:00:02",
            gateway_ip="10.0.0.1",
            name="Jina sit",
            trusted=True,
        )
        session.add(other)
        await session.commit()
    test_app.state.active_network.network_id = other.id

    response = await anonymous_api_client.post(
        "/api/v1/snapshots",
        json=node_payload(node, key="b1"),
        headers={"X-Probe-Key": node["key"]},
    )
    targets = await anonymous_api_client.get(
        "/api/v1/probe-nodes/targets", headers={"X-Probe-Key": node["key"]}
    )

    assert response.status_code == 409
    assert targets.status_code == 409


@pytest.mark.asyncio
async def test_untrusted_network_refuses_probe_node(
    api_client, anonymous_api_client, test_app
) -> None:
    node = await register(api_client)
    test_app.state.active_network.trusted = False

    response = await anonymous_api_client.post(
        "/api/v1/snapshots",
        json=node_payload(node, key="b1"),
        headers={"X-Probe-Key": node["key"]},
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_targets_list_known_devices_for_the_node(api_client, anonymous_api_client) -> None:
    node = await register(api_client)
    await api_client.post(
        "/api/v1/snapshots",
        json=snapshot_payload(
            key="router-1",
            captured_at=datetime.now(UTC),
            mac="AA-BB-CC-DD-EE-FF",
            ip="192.168.1.20",
        ),
    )

    unauthenticated = await anonymous_api_client.get("/api/v1/probe-nodes/targets")
    response = await anonymous_api_client.get(
        "/api/v1/probe-nodes/targets", headers={"X-Probe-Key": node["key"]}
    )

    assert unauthenticated.status_code == 401
    assert response.status_code == 200
    assert response.json()["targets"] == [{"mac": "aa:bb:cc:dd:ee:ff", "ip": "192.168.1.20"}]
