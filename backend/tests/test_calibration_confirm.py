from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.test_api import snapshot_payload

API = "/api/v1"
MAC = "AA-BB-CC-DD-EE-01"


async def _setup(api_client, count: int, age: int = 0):
    now = datetime.now(UTC) - timedelta(seconds=age)
    for index in range(count):
        response = await api_client.post(
            f"{API}/snapshots",
            json=snapshot_payload(key=f"k{index}", captured_at=now + timedelta(seconds=index), mac=MAC),
        )
        assert response.status_code == 201, response.text
    device = (await api_client.get(f"{API}/devices")).json()[0]["id"]
    zone = (
        await api_client.post(
            f"{API}/zones",
            json={"schema_version": "1.0", "name": "Pracovna", "x": 0, "y": 0, "width": 1, "height": 1},
        )
    ).json()["id"]
    return {"schema_version": "1.0", "device_id": device, "zone_id": zone}


@pytest.mark.asyncio
async def test_confirm_labels_recent_measurements_as_a_completed_session(api_client) -> None:
    body = await _setup(api_client, 5)

    response = await api_client.post(f"{API}/calibrations/confirm", json=body)

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["status"] == "completed"
    assert data["usable_sample_count"] == 5


@pytest.mark.asyncio
async def test_confirm_needs_enough_fresh_measurements(api_client) -> None:
    few = await _setup(api_client, 2)
    assert (await api_client.post(f"{API}/calibrations/confirm", json=few)).status_code == 422


@pytest.mark.asyncio
async def test_confirm_ignores_stale_measurements(api_client) -> None:
    stale = await _setup(api_client, 6, age=120)
    assert (await api_client.post(f"{API}/calibrations/confirm", json=stale)).status_code == 422


@pytest.mark.asyncio
async def test_confirm_refuses_while_a_session_is_running(api_client) -> None:
    body = await _setup(api_client, 5)
    started = await api_client.post(f"{API}/calibrations/sessions", json=body)
    assert started.status_code == 201
    assert (await api_client.post(f"{API}/calibrations/confirm", json=body)).status_code == 409
