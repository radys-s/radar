"""The analysis window is configuration, not a constant buried in the extractor.

These tests pin the behaviour that used to be broken: the service fetched a
120 s window while the feature extractor silently kept only the last 30 s, so a
realistically paced snapshot series never produced an estimate.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.localization.features import (
    FeatureExtractionError,
    LinkFingerprintFeatureExtractor,
    MINIMUM_WINDOW_SAMPLES,
)
from app.localization.models import MeasurementV1, SignalV1, WifiBand
from tests.test_api import snapshot_payload


def _measurement(device_id, observed_at, *, rate: float) -> MeasurementV1:
    return MeasurementV1(
        measurement_id=uuid4(),
        device_id=device_id,
        source_id="router",
        observed_at=observed_at,
        signals=(
            SignalV1.link_fingerprint(
                receiver_id="router",
                band=WifiBand.BAND_5_GHZ,
                link_rate_mbps=rate,
                rx_rate_mbps=rate,
                tx_rate_mbps=rate,
            ),
        ),
    )


def test_extractor_honours_a_widened_window() -> None:
    device_id = uuid4()
    now = datetime.now(UTC)
    # Four samples spread over 90 s: outside the 30 s default, inside a 120 s window.
    measurements = [
        _measurement(device_id, now - timedelta(seconds=ago), rate=100.0 + ago)
        for ago in (90, 60, 30, 0)
    ]

    with pytest.raises(FeatureExtractionError):
        LinkFingerprintFeatureExtractor().extract(
            device_id=device_id, measurements=measurements, window_end=now
        )

    vector = LinkFingerprintFeatureExtractor(
        window_duration=timedelta(seconds=120)
    ).extract(device_id=device_id, measurements=measurements, window_end=now)
    assert vector.sample_count == MINIMUM_WINDOW_SAMPLES


def test_extractor_rejects_a_non_positive_window() -> None:
    with pytest.raises(ValueError, match="window_duration must be positive"):
        LinkFingerprintFeatureExtractor(window_duration=timedelta(0))


async def _calibrate_two_zones(api_client, now, *, sessions_per_zone: int = 1):
    await api_client.post(
        "/api/v1/snapshots",
        json=snapshot_payload(key="seed", captured_at=now - timedelta(seconds=200)),
    )
    device_id = (await api_client.get("/api/v1/devices")).json()[0]["id"]
    zone_ids = []
    for name, x in (("Pracovna", 0.0), ("Kuchyn", 0.5)):
        response = await api_client.post(
            "/api/v1/zones",
            json={"schema_version": "1.0", "name": name, "x": x, "y": 0.0,
                  "width": 0.5, "height": 1.0},
        )
        zone_ids.append(response.json()["id"])

    sequence = 0
    for zone_id, band, rates, ago in (
        (zone_ids[0], "5_ghz", (500.0, 450.0, 400.0), 190),
        (zone_ids[1], "2.4_ghz", (50.0, 40.0, 30.0), 170),
    ):
        for repeat in range(sessions_per_zone):
            started = await api_client.post(
                "/api/v1/calibrations/sessions",
                json={"schema_version": "1.0", "device_id": device_id, "zone_id": zone_id},
            )
            session_id = started.json()["id"]
            session_ago = ago - repeat * 20
            for offset in range(4):
                sequence += 1
                await api_client.post("/api/v1/snapshots", json=snapshot_payload(
                    key=f"cal-{sequence}",
                    captured_at=now - timedelta(seconds=session_ago - offset),
                    band=band,
                    link=rates[0] + offset + repeat,
                    rx=rates[1] + offset + repeat,
                    tx=rates[2] + offset + repeat,
                ))
            stopped = await api_client.post(f"/api/v1/calibrations/sessions/{session_id}/stop")
            assert stopped.status_code == 200
    return device_id, zone_ids


@pytest.mark.asyncio
async def test_snapshots_paced_over_a_minute_still_locate(api_client) -> None:
    """A burst spread over 60 s is well inside localization_window_seconds=120."""
    now = datetime.now(UTC)
    device_id, zone_ids = await _calibrate_two_zones(api_client, now, sessions_per_zone=2)

    for index, ago in enumerate((60, 40, 20, 1)):
        await api_client.post("/api/v1/snapshots", json=snapshot_payload(
            key=f"live-{index}", captured_at=now - timedelta(seconds=ago),
            band="5_ghz", link=502 + index, rx=452 + index, tx=402 + index))

    estimate = (await api_client.get(f"/api/v1/locations/{device_id}")).json()
    assert estimate["state"] == "located", estimate
    assert estimate["reason_codes"] == []
    assert estimate["zone"]["id"] == zone_ids[0]


@pytest.mark.asyncio
async def test_estimate_survives_a_pause_after_the_last_snapshot(api_client) -> None:
    """The window is anchored on the freshest sample, so an estimate does not
    evaporate just because the dashboard is opened a little later."""
    now = datetime.now(UTC)
    device_id, zone_ids = await _calibrate_two_zones(api_client, now)

    # Series finished 45 s ago; the device is still inside stale_after_seconds.
    for index, ago in enumerate((60, 55, 50, 45)):
        await api_client.post("/api/v1/snapshots", json=snapshot_payload(
            key=f"paused-{index}", captured_at=now - timedelta(seconds=ago),
            band="5_ghz", link=502 + index, rx=452 + index, tx=402 + index))

    estimate = (await api_client.get(f"/api/v1/locations/{device_id}")).json()
    assert estimate["state"] == "located", estimate
    assert estimate["zone"]["id"] == zone_ids[0]


@pytest.mark.asyncio
async def test_a_single_snapshot_is_reported_as_insufficient(api_client) -> None:
    """One snapshot must not be dressed up as a location."""
    now = datetime.now(UTC)
    device_id, _ = await _calibrate_two_zones(api_client, now)

    await api_client.post("/api/v1/snapshots", json=snapshot_payload(
        key="lonely", captured_at=now, band="5_ghz", link=502, rx=452, tx=402))

    estimate = (await api_client.get(f"/api/v1/locations/{device_id}")).json()
    assert estimate["state"] == "unknown"
    assert estimate["reason_codes"] == ["INSUFFICIENT_SAMPLES"]


@pytest.mark.asyncio
async def test_one_session_per_zone_is_flagged_as_a_thin_model(api_client) -> None:
    """A single session per zone makes confidence meaningless, so say so."""
    now = datetime.now(UTC)
    device_id, _ = await _calibrate_two_zones(api_client, now)

    for index, ago in enumerate((60, 40, 20, 1)):
        await api_client.post("/api/v1/snapshots", json=snapshot_payload(
            key=f"thin-{index}", captured_at=now - timedelta(seconds=ago),
            band="5_ghz", link=502 + index, rx=452 + index, tx=402 + index))

    estimate = (await api_client.get(f"/api/v1/locations/{device_id}")).json()
    assert estimate["state"] == "located"
    assert "THIN_CALIBRATION" in estimate["reason_codes"], estimate


@pytest.mark.asyncio
async def test_repeated_sessions_per_zone_clear_the_thin_model_flag(api_client) -> None:
    now = datetime.now(UTC)
    device_id, _ = await _calibrate_two_zones(api_client, now, sessions_per_zone=2)

    for index, ago in enumerate((60, 40, 20, 1)):
        await api_client.post("/api/v1/snapshots", json=snapshot_payload(
            key=f"thick-{index}", captured_at=now - timedelta(seconds=ago),
            band="5_ghz", link=502 + index, rx=452 + index, tx=402 + index))

    estimate = (await api_client.get(f"/api/v1/locations/{device_id}")).json()
    assert estimate["state"] == "located"
    assert "THIN_CALIBRATION" not in estimate["reason_codes"], estimate
