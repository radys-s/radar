"""An `own_device` network is not the user's: only this computer's own radio is read.

Nothing may be pinged or discovered there, yet the readings it does produce
(the BSSIDs this laptop hears) have to flow through the ordinary snapshot,
calibration and feature path.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest import TestCase

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.db.models import CalibrationSample, Network, Observation
from app.localization.features import (
    LinkFingerprintFeatureExtractor,
    link_fingerprint_feature_names,
)
from app.localization.models import MeasurementV1, SignalV1
from app.probe import agent as agent_module
from app.probe.agent import ProbeAgent
from app.probe.network import DetectedNetwork
from app.probe.wifi import AccessPoint, OwnLink, WifiScan
from app.schemas.snapshots import ClientObservationInput

API = "/api/v1"
SCHOOL = DetectedNetwork(gateway_mac="de:ad:be:ef:00:02", gateway_ip="10.90.0.1")
BSSID_A = "a4:88:73:c0:de:01"
BSSID_B = "a4:88:73:c0:de:02"
ADAPTER = "10:2e:00:11:22:33"


def _scan(a: float = -50.0, b: float = -70.0) -> WifiScan:
    return WifiScan(
        link=OwnLink(
            bssid=BSSID_A,
            rssi_dbm=a,
            band="5GHz",
            rx_rate_mbps=866.0,
            tx_rate_mbps=780.0,
            adapter_mac=ADAPTER,
        ),
        access_points=(
            AccessPoint(bssid=BSSID_A, rssi_dbm=a),
            AccessPoint(bssid=BSSID_B, rssi_dbm=b),
        ),
    )


def _agent(test_app) -> ProbeAgent:
    async def detect():
        return SCHOOL

    return ProbeAgent(
        test_app.state.session_factory,
        test_app.state.events,
        Settings(probe_enabled=True, probe_discovery_enabled=True, stale_after_seconds=3600),
        state=test_app.state.active_network,
        detect=detect,
    )


async def _school_network_id(test_app) -> str:
    async with test_app.state.session_factory() as session:
        row = await session.scalar(select(Network).where(Network.gateway_mac == SCHOOL.gateway_mac))
        assert row is not None
        return row.id


def _forbid_lan_access(monkeypatch) -> None:
    async def no_ping(*_, **__):
        raise AssertionError("an own-device network must never be pinged")

    async def no_discovery(*_, **__):
        raise AssertionError("an own-device network must never be scanned for neighbours")

    monkeypatch.setattr(agent_module, "ping_host", no_ping)
    monkeypatch.setattr(agent_module, "discover", no_discovery)


# --- trust and scope -----------------------------------------------------------


@pytest.mark.asyncio
async def test_trust_sets_the_scope_and_exposes_it(api_client, test_app) -> None:
    await _agent(test_app).refresh_network()
    network_id = await _school_network_id(test_app)

    response = await api_client.post(
        f"{API}/networks/{network_id}/trust",
        json={"schema_version": "1.0", "scope": "own_device"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["scope"] == "own_device"
    assert response.json()["trusted"] is True

    await _agent(test_app).refresh_network()
    assert test_app.state.active_network.scope == "own_device"


@pytest.mark.asyncio
async def test_default_scope_is_lan(api_client, test_app) -> None:
    await _agent(test_app).refresh_network()
    network_id = await _school_network_id(test_app)
    response = await api_client.post(
        f"{API}/networks/{network_id}/trust", json={"schema_version": "1.0"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["scope"] == "lan"


@pytest.mark.asyncio
async def test_own_device_network_cannot_adopt_lan_history(api_client, test_app) -> None:
    await _agent(test_app).refresh_network()
    network_id = await _school_network_id(test_app)
    response = await api_client.post(
        f"{API}/networks/{network_id}/trust",
        json={"schema_version": "1.0", "scope": "own_device", "adopt_legacy": True},
    )
    assert response.status_code == 409, response.text
    async with test_app.state.session_factory() as session:
        row = await session.get(Network, network_id)
        assert row.trusted is False


# --- the agent -----------------------------------------------------------------


@pytest.mark.asyncio
async def test_own_device_cycle_records_wifi_without_touching_the_lan(
    api_client, test_app, monkeypatch
) -> None:
    _forbid_lan_access(monkeypatch)

    async def fake_scan(**_):
        return _scan()

    monkeypatch.setattr(agent_module, "read_wifi_scan", fake_scan)

    agent = _agent(test_app)
    await agent.refresh_network()
    network_id = await _school_network_id(test_app)
    await api_client.post(
        f"{API}/networks/{network_id}/trust",
        json={"schema_version": "1.0", "scope": "own_device"},
    )

    assert await agent.run_once() == 1

    async with test_app.state.session_factory() as session:
        rows = (await session.scalars(select(Observation))).all()
    assert len(rows) == 1
    assert rows[0].wifi_scan == {BSSID_A: -50.0, BSSID_B: -70.0}


@pytest.mark.asyncio
async def test_own_device_cycle_without_a_connection_records_nothing(
    api_client, test_app, monkeypatch
) -> None:
    _forbid_lan_access(monkeypatch)

    async def no_scan(**_):
        return None

    monkeypatch.setattr(agent_module, "read_wifi_scan", no_scan)

    agent = _agent(test_app)
    await agent.refresh_network()
    network_id = await _school_network_id(test_app)
    await api_client.post(
        f"{API}/networks/{network_id}/trust",
        json={"schema_version": "1.0", "scope": "own_device"},
    )
    assert await agent.run_once() == 0
    async with test_app.state.session_factory() as session:
        assert (await session.scalars(select(Observation))).all() == []


@pytest.mark.asyncio
async def test_wifi_samples_count_as_calibration_signal(
    api_client, test_app, monkeypatch
) -> None:
    _forbid_lan_access(monkeypatch)

    async def fake_scan(**_):
        return _scan()

    monkeypatch.setattr(agent_module, "read_wifi_scan", fake_scan)

    agent = _agent(test_app)
    await agent.refresh_network()
    network_id = await _school_network_id(test_app)
    await api_client.post(
        f"{API}/networks/{network_id}/trust",
        json={"schema_version": "1.0", "scope": "own_device"},
    )
    await agent.run_once()

    devices = (await api_client.get(f"{API}/devices")).json()
    assert [device["mac"] for device in devices] == [ADAPTER]
    zone = await api_client.post(
        f"{API}/zones",
        json={"schema_version": "1.0", "name": "Ucebna", "x": 0, "y": 0, "width": 1, "height": 1},
    )
    started = await api_client.post(
        f"{API}/calibrations/sessions",
        json={"schema_version": "1.0", "device_id": devices[0]["id"], "zone_id": zone.json()["id"]},
    )
    assert started.status_code == 201, started.text
    for _ in range(4):
        assert await agent.run_once() == 1

    stopped = await api_client.post(f"{API}/calibrations/sessions/{started.json()['id']}/stop")
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["usable_sample_count"] == 4

    async with test_app.state.session_factory() as session:
        samples = (await session.scalars(select(CalibrationSample))).all()
    assert {tuple(sorted(sample.wifi_scan)) for sample in samples} == {(BSSID_A, BSSID_B)}


# --- validation and features ---------------------------------------------------


def test_client_observation_rejects_an_impossible_reading() -> None:
    with pytest.raises(ValueError):
        ClientObservationInput(mac=ADAPTER, wifi_scan={BSSID_A: 12.0})
    with pytest.raises(ValueError):
        ClientObservationInput(mac=ADAPTER, wifi_scan={"not-a-mac": -60.0})


def test_signal_rejects_out_of_range_wifi() -> None:
    with pytest.raises(ValueError):
        SignalV1.link_fingerprint(receiver_id="probe", band=None, link_rate_mbps=None, rx_rate_mbps=None, tx_rate_mbps=None, wifi={BSSID_A: 5.0})


class WifiFeatureTests(TestCase):
    def _measurements(self, readings: list[dict[str, float]]) -> list[MeasurementV1]:
        start = datetime(2026, 10, 27, 12, 0, tzinfo=UTC)
        return [
            MeasurementV1(
                measurement_id=f"m{index}",
                source_id="probe",
                device_id="pc",
                observed_at=start + timedelta(seconds=index),
                signals=(SignalV1.link_fingerprint(receiver_id="probe", band=None, link_rate_mbps=None, rx_rate_mbps=None, tx_rate_mbps=None, wifi=wifi),),
            )
            for index, wifi in enumerate(readings)
        ]

    def test_wifi_columns_follow_the_fixed_bssid_order(self) -> None:
        names = link_fingerprint_feature_names(0, [BSSID_A, BSSID_B])
        base = link_fingerprint_feature_names(0)
        assert names[: len(base)] == base
        assert names[len(base) :] == (
            "wifi_a48873c0de01_dbm",
            "wifi_a48873c0de02_dbm",
        )

    def test_unheard_access_point_sits_at_the_floor(self) -> None:
        extractor = LinkFingerprintFeatureExtractor(wifi_bssids=[BSSID_A, BSSID_B])
        measurements = self._measurements([{BSSID_A: -50.0}] * 5)
        result = extractor.extract(
            device_id="pc",
            measurements=measurements,
            window_end=measurements[-1].observed_at + timedelta(seconds=1),
        )
        values = dict(zip(result.feature_names, result.values, strict=True))
        assert values["wifi_a48873c0de01_dbm"] == -50.0
        assert values["wifi_a48873c0de02_dbm"] == -100.0

    def test_schema_is_unchanged_without_bssids(self) -> None:
        self.assertEqual(
            link_fingerprint_feature_names(2), link_fingerprint_feature_names(2, [])
        )

    def test_duplicate_bssids_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            LinkFingerprintFeatureExtractor(wifi_bssids=[BSSID_A, BSSID_A])
