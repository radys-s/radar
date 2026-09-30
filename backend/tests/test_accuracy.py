from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.ports.localization import CalibrationWindow, EngineEstimate
from app.services.accuracy import InsufficientData, SessionWindow, evaluate_sessions
from tests.test_api import snapshot_payload

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class RoomByBand:
    """Fake engine: names the zone whose training windows share the input's band."""

    def __init__(self, answer=None) -> None:
        self.answer = answer
        self.trained_on: list[tuple[str, ...]] = []

    async def estimate(self, *, device_id, current_measurements, calibration_windows, evaluated_at):
        self.trained_on.append(tuple(window.zone_id for window in calibration_windows))
        zone_id = self.answer
        if zone_id is None:
            band = current_measurements[0].fingerprint.band
            zone_id = next(
                window.zone_id
                for window in calibration_windows
                if window.measurements[0].fingerprint.band == band
            )
        return EngineEstimate(
            state="located", zone_id=zone_id, confidence=0.9,
            alternatives=(), reason_codes=(), method="link_fingerprint_v1",
        )


def session(session_id: str, zone_id: str, band: str) -> SessionWindow:
    from app.ports.localization import FingerprintMeasurement, LinkFingerprint

    measurement = FingerprintMeasurement(
        measurement_id=f"00000000-0000-0000-0000-{session_id:0>12}",
        source_id="s",
        observed_at=NOW,
        fingerprint=LinkFingerprint(band=band, link_rate_mbps=1, rx_rate_mbps=1, tx_rate_mbps=1),
    )
    return SessionWindow(session_id, CalibrationWindow(zone_id, NOW, (measurement,)))


async def test_held_out_session_is_never_in_its_own_training_set() -> None:
    engine = RoomByBand()
    sessions = [session("1", "a", "5"), session("2", "a", "5"), session("3", "b", "2"), session("4", "b", "2")]

    result = await evaluate_sessions(engine, "d", sessions)

    assert (result.tested, result.correct) == (4, 4)
    assert all(len(trained) == 3 for trained in engine.trained_on)


async def test_wrong_and_unlocated_answers_are_counted_in_the_confusion_matrix() -> None:
    engine = RoomByBand(answer="a")
    sessions = [session("1", "a", "5"), session("2", "a", "5"), session("3", "b", "2"), session("4", "b", "2")]

    result = await evaluate_sessions(engine, "d", sessions)

    assert (result.tested, result.correct) == (4, 2)
    assert result.per_zone == {"a": (2, 2), "b": (2, 0)}
    assert result.confusion[("b", "a")] == 2


async def test_single_session_rooms_train_but_are_not_scored() -> None:
    engine = RoomByBand()
    sessions = [session("1", "a", "5"), session("2", "a", "5"), session("3", "b", "2")]

    result = await evaluate_sessions(engine, "d", sessions)

    assert result.tested == 2
    assert set(result.per_zone) == {"a"}
    assert all("b" in trained for trained in engine.trained_on)


async def test_refuses_to_score_without_a_repeat_session() -> None:
    with pytest.raises(InsufficientData):
        await evaluate_sessions(RoomByBand(), "d", [session("1", "a", "5"), session("2", "b", "2")])
    with pytest.raises(InsufficientData):
        await evaluate_sessions(RoomByBand(), "d", [session("1", "a", "5"), session("2", "a", "5")])


async def calibrate(api_client, device_id, zone_id, band, rates, first_seconds_ago, key) -> None:
    now = datetime.now(UTC)
    started = await api_client.post(
        "/api/v1/calibrations/sessions",
        json={"schema_version": "1.0", "device_id": device_id, "zone_id": zone_id},
    )
    assert started.status_code == 201, started.text
    for offset in range(4):
        response = await api_client.post(
            "/api/v1/snapshots",
            json=snapshot_payload(
                key=f"{key}-{offset}",
                captured_at=now - timedelta(seconds=first_seconds_ago - offset),
                band=band,
                link=rates[0] + offset, rx=rates[1] + offset, tx=rates[2] + offset,
            ),
        )
        assert response.status_code == 201
    stopped = await api_client.post(f"/api/v1/calibrations/sessions/{started.json()['id']}/stop")
    assert stopped.status_code == 200


async def make_zones(api_client) -> list[str]:
    ids = []
    for name, x in (("Pracovna", 0.0), ("Kuchyn", 0.5)):
        response = await api_client.post(
            "/api/v1/zones",
            json={"schema_version": "1.0", "name": name, "x": x, "y": 0.0, "width": 0.5, "height": 1.0},
        )
        ids.append(response.json()["id"])
    return ids


async def first_device(api_client) -> str:
    now = datetime.now(UTC)
    await api_client.post("/api/v1/snapshots", json=snapshot_payload(key="seed", captured_at=now - timedelta(seconds=110)))
    return (await api_client.get("/api/v1/devices")).json()[0]["id"]


async def test_accuracy_report_scores_separable_rooms_perfectly(api_client) -> None:
    device_id = await first_device(api_client)
    work, kitchen = await make_zones(api_client)
    await calibrate(api_client, device_id, work, "5_ghz", (500, 450, 400), 100, "w1")
    await calibrate(api_client, device_id, kitchen, "2.4_ghz", (50, 40, 30), 90, "k1")
    await calibrate(api_client, device_id, work, "5_ghz", (505, 455, 405), 80, "w2")
    await calibrate(api_client, device_id, kitchen, "2.4_ghz", (55, 45, 35), 70, "k2")

    report = (await api_client.get("/api/v1/accuracy")).json()

    assert report["method"] == "leave_one_session_out"
    [device] = report["devices"]
    assert device["status"] == "evaluated"
    assert (device["tested"], device["correct"], device["accuracy"]) == (4, 4, 1.0)
    assert {zone["zone"]["name"] for zone in device["zones"]} == {"Pracovna", "Kuchyn"}
    assert all(cell["actual_zone_id"] == cell["predicted_zone_id"] for cell in device["confusion"])


async def test_accuracy_report_says_when_there_is_not_enough_data(api_client) -> None:
    device_id = await first_device(api_client)
    work, kitchen = await make_zones(api_client)
    await calibrate(api_client, device_id, work, "5_ghz", (500, 450, 400), 100, "w1")
    await calibrate(api_client, device_id, kitchen, "2.4_ghz", (50, 40, 30), 90, "k1")

    [device] = (await api_client.get("/api/v1/accuracy")).json()["devices"]

    assert device["status"] == "insufficient_data"
    assert device["accuracy"] is None
    assert "twice" in device["reason"]


async def test_accuracy_is_empty_without_a_trusted_network(api_client, test_app) -> None:
    test_app.state.active_network.trusted = False

    assert (await api_client.get("/api/v1/accuracy")).json()["devices"] == []
