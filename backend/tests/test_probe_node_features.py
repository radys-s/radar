"""A second vantage point must add features without breaking anything that exists.

These tests prove the plumbing, not the physics: whether a Wi-Fi node really
adds information about rooms is what the accuracy page measures on real data.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.adapters.localization_core import LinkFingerprintLocalizationAdapter
from app.localization import (
    LinkFingerprintFeatureExtractor,
    MeasurementV1,
    SignalV1,
)
from app.localization.features import (
    LINK_FINGERPRINT_FEATURE_NAMES,
    link_fingerprint_feature_names,
)
from app.ports.localization import CalibrationWindow, FingerprintMeasurement, LinkFingerprint
from app.services.accuracy import SessionWindow, evaluate_sessions
from tests.test_probe_nodes import node_payload, register

DEVICE = UUID("00000000-0000-0000-0000-000000000001")
ZONE_A = "00000000-0000-0000-0000-000000000101"
ZONE_B = "00000000-0000-0000-0000-000000000102"
END = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
NODE_1 = "node-source-1"
NODE_2 = "node-source-2"


def signal(receiver: str, rtt: float, *, link: float | None = None):
    return SignalV1.link_fingerprint(
        receiver_id=receiver,
        band=None,
        link_rate_mbps=link,
        rx_rate_mbps=None,
        tx_rate_mbps=None,
        rtt_ms=rtt,
        rtt_jitter_ms=1.0,
        loss_ratio=0.0,
    )


def measurements(*receivers_and_rtt: tuple[str, float]) -> list[MeasurementV1]:
    result = []
    for index in range(4):
        result.append(
            MeasurementV1(
                measurement_id=uuid4(),
                device_id=DEVICE,
                source_id="s",
                observed_at=END - timedelta(seconds=3 - index),
                signals=tuple(signal(receiver, rtt + index) for receiver, rtt in receivers_and_rtt),
            )
        )
    return result


def test_without_nodes_the_schema_is_unchanged() -> None:
    vector = LinkFingerprintFeatureExtractor().extract(
        device_id=DEVICE, measurements=measurements(("pc", 10.0)), window_end=END
    )

    assert vector.feature_names == LINK_FINGERPRINT_FEATURE_NAMES
    assert len(vector.feature_names) == 22


def test_each_node_adds_its_own_latency_columns_in_fixed_order() -> None:
    extractor = LinkFingerprintFeatureExtractor(probe_node_ids=[NODE_1, NODE_2])
    vector = extractor.extract(
        device_id=DEVICE,
        measurements=measurements(("pc", 10.0), (NODE_1, 30.0), (NODE_2, 50.0)),
        window_end=END,
    )

    assert vector.feature_names == link_fingerprint_feature_names(2)
    assert len(vector.feature_names) == 22 + 18
    values = dict(zip(vector.feature_names, vector.values, strict=True))
    # The PC's own latency stays pooled apart from the nodes'.
    assert values["rtt_median"] == pytest.approx(11.5)
    assert values["node1_rtt_median"] == pytest.approx(31.5)
    assert values["node2_rtt_median"] == pytest.approx(51.5)
    assert values["node1_rtt_missing"] == 0.0


def test_a_silent_node_is_flagged_missing_not_an_error() -> None:
    extractor = LinkFingerprintFeatureExtractor(probe_node_ids=[NODE_1, NODE_2])
    vector = extractor.extract(
        device_id=DEVICE, measurements=measurements(("pc", 10.0), (NODE_1, 30.0)), window_end=END
    )

    values = dict(zip(vector.feature_names, vector.values, strict=True))
    assert vector.feature_names == link_fingerprint_feature_names(2)
    assert values["node2_rtt_missing"] == 1.0
    assert values["node2_rtt_median"] is None
    assert values["node1_rtt_missing"] == 0.0


def fingerprint_measurement(
    sequence: int, end: datetime, source: str, rtt: float, *, node: bool
) -> FingerprintMeasurement:
    return FingerprintMeasurement(
        measurement_id=str(UUID(f"00000000-0000-0000-0001-{sequence:012d}")),
        source_id=source,
        observed_at=end,
        fingerprint=LinkFingerprint(
            band=None,
            link_rate_mbps=None,
            rx_rate_mbps=None,
            tx_rate_mbps=None,
            rtt_ms=rtt,
            rtt_jitter_ms=1.0,
            loss_ratio=0.0,
        ),
        probe_node=node,
    )


def window(zone: str, sequence: int, end: datetime, node_rtt: float | None) -> CalibrationWindow:
    """Two rooms with the SAME PC latency; only the node's latency tells them apart."""
    items = []
    for index in range(4):
        at = end - timedelta(seconds=3 - index)
        items.append(fingerprint_measurement(sequence + index * 2, at, "pc", 20.0 + index, node=False))
        if node_rtt is not None:
            items.append(
                fingerprint_measurement(sequence + index * 2 + 1, at, NODE_1, node_rtt + index, node=True)
            )
    return CalibrationWindow(zone_id=zone, window_end=end, measurements=tuple(items))


def adapter() -> LinkFingerprintLocalizationAdapter:
    return LinkFingerprintLocalizationAdapter(stale_after_seconds=3600, window_seconds=30)


@pytest.mark.asyncio
async def test_node_latency_separates_rooms_the_first_vantage_point_cannot() -> None:
    windows = tuple(
        window(zone, base + shift * 100, END - timedelta(minutes=minutes), node_rtt)
        for zone, base, node_rtt in ((ZONE_A, 1000, 10.0), (ZONE_B, 5000, 60.0))
        for shift, minutes in ((0, 5), (1, 3))
    )
    live = window(ZONE_B, 9000, END, 61.0).measurements

    estimate = await adapter().estimate(
        device_id=str(DEVICE), current_measurements=live, calibration_windows=windows, evaluated_at=END
    )

    assert estimate.state == "located"
    assert estimate.zone_id == ZONE_B


@pytest.mark.asyncio
async def test_node_is_worth_exactly_what_it_adds_in_the_accuracy_evaluation() -> None:
    sessions = [
        SessionWindow(
            session_id=f"{zone}-{repeat}",
            window=window(zone, base + repeat * 100, END - timedelta(minutes=10 - repeat * 3), node_rtt),
        )
        for zone, base, node_rtt in ((ZONE_A, 1000, 10.0), (ZONE_B, 5000, 60.0))
        for repeat in range(3)
    ]
    without_node = [
        SessionWindow(
            session_id=item.session_id,
            window=CalibrationWindow(
                zone_id=item.window.zone_id,
                window_end=item.window.window_end,
                measurements=tuple(m for m in item.window.measurements if not m.probe_node),
            ),
        )
        for item in sessions
    ]

    with_node = await evaluate_sessions(adapter(), str(DEVICE), sessions)
    baseline = await evaluate_sessions(adapter(), str(DEVICE), without_node)

    assert with_node.correct == with_node.tested == 6
    assert baseline.correct < baseline.tested


@pytest.mark.asyncio
async def test_a_node_missing_at_inference_still_gives_an_estimate() -> None:
    windows = tuple(
        window(zone, base + shift * 100, END - timedelta(minutes=minutes), node_rtt)
        for zone, base, node_rtt in ((ZONE_A, 1000, 10.0), (ZONE_B, 5000, 60.0))
        for shift, minutes in ((0, 5), (1, 3))
    )
    live = window(ZONE_A, 9000, END, None).measurements

    estimate = await adapter().estimate(
        device_id=str(DEVICE), current_measurements=live, calibration_windows=windows, evaluated_at=END
    )

    assert estimate.state in {"located", "unknown"}
    assert estimate.method in {"link_fingerprint_v1", None}


@pytest.mark.asyncio
async def test_old_calibrations_without_the_node_survive_its_arrival() -> None:
    windows = tuple(
        window(zone, base, END - timedelta(minutes=minutes), None)
        for zone, base, minutes in ((ZONE_A, 1000, 5), (ZONE_B, 5000, 3))
    )
    live = window(ZONE_A, 9000, END, 10.0).measurements

    estimate = await adapter().estimate(
        device_id=str(DEVICE), current_measurements=live, calibration_windows=windows, evaluated_at=END
    )

    assert estimate.state in {"located", "unknown"}


@pytest.mark.asyncio
async def test_accuracy_report_counts_nodes_and_can_ignore_them(api_client, anonymous_api_client) -> None:
    node = await register(api_client)
    sent = await anonymous_api_client.post(
        "/api/v1/snapshots",
        json=node_payload(node, key="b1"),
        headers={"X-Probe-Key": node["key"]},
    )
    assert sent.status_code == 201, sent.text

    with_nodes = (await api_client.get("/api/v1/accuracy")).json()
    baseline = (await api_client.get("/api/v1/accuracy?probe_nodes=off")).json()

    assert with_nodes["probe_nodes_used"] == 1
    assert baseline["probe_nodes_used"] == 0
