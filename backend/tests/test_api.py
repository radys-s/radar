from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest


def snapshot_payload(
    *,
    key: str,
    captured_at: datetime,
    mac: str = "AA-BB-CC-DD-EE-FF",
    ip: str = "192.168.1.20",
    band: str = "5_ghz",
    link: float | None = 500,
    rx: float | None = 450,
    tx: float | None = 400,
    rtt_ms: float | None = None,
    rtt_jitter_ms: float | None = None,
    loss_ratio: float | None = None,
    kind: str = "router_ui_visible",
    source_key: str = "router-visible-test",
) -> dict:
    return {
        "schema_version": "1.0",
        "idempotency_key": key,
        "captured_at": captured_at.isoformat(),
        "source": {
            "source_key": source_key,
            "name": "Visible router UI test fixture",
            "kind": kind,
        },
        "clients": [
            {
                "mac": mac,
                "ip": ip,
                "reported_name": "Test phone",
                "band": band,
                "link_rate_mbps": link,
                "rx_rate_mbps": rx,
                "tx_rate_mbps": tx,
                "connected_seconds": 120,
                "active": True,
                "rtt_ms": rtt_ms,
                "rtt_jitter_ms": rtt_jitter_ms,
                "loss_ratio": loss_ratio,
            }
        ],
    }


@pytest.mark.asyncio
async def test_health_and_capabilities(api_client) -> None:
    health = await api_client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["timestamp"].endswith("Z")

    capabilities = (await api_client.get("/api/v1/capabilities")).json()
    assert capabilities["rssi_available"] is False
    assert capabilities["localization_method"] == "link_fingerprint_v1"
    assert "ip" not in capabilities["localization_features"]


@pytest.mark.asyncio
async def test_snapshot_is_idempotent_and_normalizes_mac(api_client) -> None:
    payload = snapshot_payload(key="same-snapshot", captured_at=datetime.now(UTC))
    first = await api_client.post("/api/v1/snapshots", json=payload)
    second = await api_client.post("/api/v1/snapshots", json=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["snapshot_id"] == second.json()["snapshot_id"]
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True

    devices = (await api_client.get("/api/v1/devices")).json()
    assert len(devices) == 1
    assert devices[0]["mac"] == "aa:bb:cc:dd:ee:ff"
    assert devices[0]["last_link_rate_mbps"] == 500
    assert devices[0]["last_rx_rate_mbps"] == 450
    assert devices[0]["last_tx_rate_mbps"] == 400
    history = (
        await api_client.get(f"/api/v1/devices/{devices[0]['id']}/history")
    ).json()
    assert len(history["observations"]) == 1


@pytest.mark.asyncio
async def test_unpacked_chrome_extension_can_post_snapshot_without_manual_origin_config(
    anonymous_api_client,
) -> None:
    origin = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
    response = await anonymous_api_client.post(
        "/api/v1/snapshots",
        headers={"Origin": origin},
        json=snapshot_payload(key="extension-origin", captured_at=datetime.now(UTC)),
    )
    assert response.status_code == 201
    assert response.headers["access-control-allow-origin"] == origin

    rejected = await anonymous_api_client.post(
        "/api/v1/snapshots",
        headers={"Origin": "https://attacker.example"},
        json=snapshot_payload(key="bad-origin", captured_at=datetime.now(UTC)),
    )
    assert rejected.status_code == 403


@pytest.mark.asyncio
async def test_ip_change_does_not_create_a_second_identity(api_client) -> None:
    now = datetime.now(UTC)
    await api_client.post(
        "/api/v1/snapshots",
        json=snapshot_payload(key="ip-1", captured_at=now, ip="192.168.1.20"),
    )
    await api_client.post(
        "/api/v1/snapshots",
        json=snapshot_payload(key="ip-2", captured_at=now + timedelta(milliseconds=1), ip="192.168.1.99"),
    )
    devices = (await api_client.get("/api/v1/devices")).json()
    assert len(devices) == 1
    history = (
        await api_client.get(f"/api/v1/devices/{devices[0]['id']}/history")
    ).json()["observations"]
    assert [item["ip"] for item in history] == ["192.168.1.99", "192.168.1.20"]


@pytest.mark.asyncio
async def test_stale_device_is_not_reported_active(api_client) -> None:
    old = datetime.now(UTC) - timedelta(hours=2)
    await api_client.post(
        "/api/v1/snapshots",
        json=snapshot_payload(key="stale-device", captured_at=old),
    )
    device = (await api_client.get("/api/v1/devices")).json()[0]
    assert device["active"] is False


@pytest.mark.asyncio
async def test_zone_create_and_list(api_client) -> None:
    payload = {
        "schema_version": "1.0",
        "name": "Pracovna",
        "x": 0.1,
        "y": 0.2,
        "width": 0.3,
        "height": 0.4,
    }
    created = await api_client.post("/api/v1/zones", json=payload)
    assert created.status_code == 201
    assert created.json()["name"] == "Pracovna"
    assert (await api_client.get("/api/v1/zones")).json()[0]["id"] == created.json()["id"]


@pytest.mark.asyncio
async def test_without_two_zone_calibration_location_is_model_not_ready(api_client) -> None:
    response = await api_client.post(
        "/api/v1/snapshots",
        json=snapshot_payload(key="uncalibrated", captured_at=datetime.now(UTC)),
    )
    assert response.status_code == 201
    estimate = (await api_client.get("/api/v1/locations")).json()[0]
    assert estimate["state"] == "unknown"
    assert estimate["zone"] is None
    assert estimate["confidence"] is None
    assert estimate["reason_codes"] == ["MODEL_NOT_READY"]


@pytest.mark.asyncio
async def test_calibration_rejects_snapshots_without_visible_link_rates(api_client) -> None:
    now = datetime.now(UTC)
    await api_client.post(
        "/api/v1/snapshots",
        json=snapshot_payload(key="device-without-detail", captured_at=now),
    )
    device_id = (await api_client.get("/api/v1/devices")).json()[0]["id"]
    zone = await api_client.post(
        "/api/v1/zones",
        json={
            "schema_version": "1.0",
            "name": "Pokoj",
            "x": 0,
            "y": 0,
            "width": 1,
            "height": 1,
        },
    )
    started = await api_client.post(
        "/api/v1/calibrations/sessions",
        json={
            "schema_version": "1.0",
            "device_id": device_id,
            "zone_id": zone.json()["id"],
        },
    )
    session_id = started.json()["id"]
    for index in range(4):
        await api_client.post(
            "/api/v1/snapshots",
            json=snapshot_payload(
                key=f"collapsed-{index}",
                captured_at=now + timedelta(seconds=index),
                link=None,
                rx=None,
                tx=None,
            ),
        )

    stopped = await api_client.post(f"/api/v1/calibrations/sessions/{session_id}/stop")
    assert stopped.status_code == 422
    assert "requires at least 4 measurements" in stopped.json()["detail"]


@pytest.mark.asyncio
async def test_real_snapshot_calibration_produces_coarse_zone_estimate(api_client) -> None:
    now = datetime.now(UTC)
    initial = await api_client.post(
        "/api/v1/snapshots",
        json=snapshot_payload(key="initial", captured_at=now - timedelta(seconds=29)),
    )
    assert initial.status_code == 201
    device_id = (await api_client.get("/api/v1/devices")).json()[0]["id"]

    zone_ids = []
    for name, x in (("Pracovna", 0.0), ("Kuchyn", 0.5)):
        response = await api_client.post(
            "/api/v1/zones",
            json={
                "schema_version": "1.0",
                "name": name,
                "x": x,
                "y": 0.0,
                "width": 0.5,
                "height": 1.0,
            },
        )
        zone_ids.append(response.json()["id"])

    calibration_sets = (
        (zone_ids[0], "5_ghz", (500.0, 450.0, 400.0), 26),
        (zone_ids[1], "2.4_ghz", (50.0, 40.0, 30.0), 16),
    )
    sequence = 0
    for zone_id, band, rates, seconds_ago in calibration_sets:
        started = await api_client.post(
            "/api/v1/calibrations/sessions",
            json={"schema_version": "1.0", "device_id": device_id, "zone_id": zone_id},
        )
        assert started.status_code == 201
        session_id = started.json()["id"]
        for offset in range(4):
            sequence += 1
            response = await api_client.post(
                "/api/v1/snapshots",
                json=snapshot_payload(
                    key=f"cal-{sequence}",
                    captured_at=now - timedelta(seconds=seconds_ago - offset),
                    band=band,
                    link=rates[0] + offset,
                    rx=rates[1] + offset,
                    tx=rates[2] + offset,
                ),
            )
            assert response.status_code == 201
        stopped = await api_client.post(f"/api/v1/calibrations/sessions/{session_id}/stop")
        assert stopped.status_code == 200
        assert stopped.json()["sample_count"] == 4

    sessions = (await api_client.get(
        "/api/v1/calibrations/sessions", params={"device_id": device_id}
    )).json()
    assert len(sessions) == 2
    assert all(session["status"] == "completed" for session in sessions)

    for offset in range(4):
        sequence += 1
        response = await api_client.post(
            "/api/v1/snapshots",
            json=snapshot_payload(
                key=f"inference-{sequence}",
                captured_at=now - timedelta(seconds=3 - offset),
                band="5_ghz",
                link=502 + offset,
                rx=452 + offset,
                tx=402 + offset,
            ),
        )
        assert response.status_code == 201

    estimate_response = await api_client.get(f"/api/v1/locations/{device_id}")
    assert estimate_response.status_code == 200
    estimate = estimate_response.json()
    assert estimate["state"] == "located"
    assert estimate["zone"]["id"] == zone_ids[0]
    assert 0 <= estimate["confidence"] <= 1
    assert estimate["method"] == "link_fingerprint_v1"
    assert estimate["alternatives"]
