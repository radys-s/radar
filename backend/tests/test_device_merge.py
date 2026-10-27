from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.test_api import snapshot_payload

API = "/api/v1"
PHONE_OLD = "AA-BB-CC-DD-EE-01"
PHONE_NEW = "AA-BB-CC-DD-EE-02"


async def _post(api_client, key, mac, at=None):
    response = await api_client.post(
        f"{API}/snapshots",
        json=snapshot_payload(key=key, captured_at=at or datetime.now(UTC), mac=mac),
    )
    assert response.status_code == 201, response.text


async def _ids(api_client) -> dict[str, str]:
    return {d["mac"]: d["id"] for d in (await api_client.get(f"{API}/devices")).json()}


async def _zone(api_client) -> str:
    response = await api_client.post(
        f"{API}/zones",
        json={"schema_version": "1.0", "name": "Pracovna", "x": 0, "y": 0, "width": 1, "height": 1},
    )
    return response.json()["id"]


async def _merge(api_client, source, target):
    return await api_client.post(f"{API}/devices/{source}/merge", json={"target_id": target})


@pytest.mark.asyncio
async def test_merge_moves_history_and_hides_the_old_device(api_client) -> None:
    now = datetime.now(UTC)
    await _post(api_client, "a", PHONE_OLD, now - timedelta(seconds=20))
    await _post(api_client, "b", PHONE_NEW, now)
    ids = await _ids(api_client)

    merged = await _merge(api_client, ids["aa:bb:cc:dd:ee:01"], ids["aa:bb:cc:dd:ee:02"])

    assert merged.status_code == 200, merged.text
    assert merged.json()["id"] == ids["aa:bb:cc:dd:ee:02"]
    devices = (await api_client.get(f"{API}/devices")).json()
    assert [d["mac"] for d in devices] == ["aa:bb:cc:dd:ee:02"]


@pytest.mark.asyncio
async def test_old_mac_resolves_to_the_target_afterwards(api_client) -> None:
    await _post(api_client, "a", PHONE_OLD)
    await _post(api_client, "b", PHONE_NEW)
    ids = await _ids(api_client)
    await _merge(api_client, ids["aa:bb:cc:dd:ee:01"], ids["aa:bb:cc:dd:ee:02"])

    await _post(api_client, "c", PHONE_OLD)

    devices = (await api_client.get(f"{API}/devices")).json()
    assert [d["mac"] for d in devices] == ["aa:bb:cc:dd:ee:02"]


@pytest.mark.asyncio
async def test_merge_rejects_self_unknown_and_repeated(api_client) -> None:
    await _post(api_client, "a", PHONE_OLD)
    await _post(api_client, "b", PHONE_NEW)
    ids = await _ids(api_client)
    old, new = ids["aa:bb:cc:dd:ee:01"], ids["aa:bb:cc:dd:ee:02"]

    assert (await _merge(api_client, old, old)).status_code == 409
    missing = "00000000-0000-4000-8000-000000000000"
    assert (await _merge(api_client, old, missing)).status_code == 404
    assert (await _merge(api_client, old, new)).status_code == 200
    assert (await _merge(api_client, old, new)).status_code == 409


@pytest.mark.asyncio
async def test_merge_cancels_the_sources_active_calibration_when_target_has_one(
    api_client,
) -> None:
    await _post(api_client, "a", PHONE_OLD)
    await _post(api_client, "b", PHONE_NEW)
    ids = await _ids(api_client)
    old, new = ids["aa:bb:cc:dd:ee:01"], ids["aa:bb:cc:dd:ee:02"]
    zone = await _zone(api_client)
    for device in (old, new):
        started = await api_client.post(
            f"{API}/calibrations/sessions",
            json={"schema_version": "1.0", "device_id": device, "zone_id": zone},
        )
        assert started.status_code == 201, started.text

    assert (await _merge(api_client, old, new)).status_code == 200

    sessions = (await api_client.get(f"{API}/calibrations/sessions")).json()
    assert {s["device_id"] for s in sessions} == {new}
    assert sum(s["status"] == "active" for s in sessions) == 1
