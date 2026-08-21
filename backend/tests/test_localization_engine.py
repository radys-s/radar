from datetime import datetime, timedelta, timezone
from unittest import TestCase
from uuid import UUID

from app.localization import (
    CalibrationWindowV1,
    InMemoryModelStore,
    LinkFingerprintCalibrator,
    LocalizationEngine,
    LocationState,
    MeasurementV1,
    ReasonCode,
    SignalV1,
    WifiBand,
)


# Explicit deterministic test fixtures; these are not product defaults or seed data.
DEVICE_ID = UUID("00000000-0000-0000-0000-000000000001")
ZONE_OFFICE_ID = UUID("00000000-0000-0000-0000-000000000101")
ZONE_KITCHEN_ID = UUID("00000000-0000-0000-0000-000000000102")
BASE_TIME = datetime(2026, 8, 10, 12, 0, tzinfo=timezone.utc)


def link_measurement(
    *,
    sequence: int,
    at: datetime,
    band: WifiBand | None,
    link_rate: float | None,
    rx_rate: float | None,
    tx_rate: float | None,
) -> MeasurementV1:
    return MeasurementV1(
        measurement_id=UUID(f"00000000-0000-0000-0001-{sequence:012d}"),
        device_id=DEVICE_ID,
        source_id="router:test-fixture",
        observed_at=at,
        signals=(
            SignalV1.link_fingerprint(
                receiver_id="router:test-fixture",
                band=band,
                link_rate_mbps=link_rate,
                rx_rate_mbps=rx_rate,
                tx_rate_mbps=tx_rate,
            ),
        ),
    )


def fixture_window(
    *,
    zone_id: UUID,
    end: datetime,
    sequence_start: int,
    band: WifiBand,
    rates: tuple[tuple[float, float, float], ...],
) -> CalibrationWindowV1:
    measurements = tuple(
        link_measurement(
            sequence=sequence_start + index,
            at=end - timedelta(seconds=5 * (len(rates) - index - 1)),
            band=band,
            link_rate=values[0],
            rx_rate=values[1],
            tx_rate=values[2],
        )
        for index, values in enumerate(rates)
    )
    return CalibrationWindowV1(zone_id=zone_id, window_end=end, measurements=measurements)


def calibrated_store() -> InMemoryModelStore:
    office_window = fixture_window(
        zone_id=ZONE_OFFICE_ID,
        end=BASE_TIME - timedelta(minutes=2),
        sequence_start=100,
        band=WifiBand.BAND_5_GHZ,
        rates=((200, 180, 160), (210, 185, 165), (205, 182, 162), (215, 190, 170)),
    )
    kitchen_window = fixture_window(
        zone_id=ZONE_KITCHEN_ID,
        end=BASE_TIME - timedelta(minutes=1),
        sequence_start=200,
        band=WifiBand.BAND_2_4_GHZ,
        rates=((30, 25, 20), (35, 28, 22), (32, 26, 21), (34, 27, 23)),
    )
    store = InMemoryModelStore()
    LinkFingerprintCalibrator().calibrate_and_save(
        device_id=DEVICE_ID,
        windows=(office_window, kitchen_window),
        model_store=store,
    )
    return store


class LocalizationEngineTests(TestCase):
    def test_without_calibration_returns_model_not_ready(self) -> None:
        measurement = link_measurement(
            sequence=1,
            at=BASE_TIME,
            band=WifiBand.BAND_5_GHZ,
            link_rate=200,
            rx_rate=180,
            tx_rate=160,
        )

        estimate = LocalizationEngine().estimate(
            device_id=DEVICE_ID,
            measurements=(measurement,),
            evaluated_at=BASE_TIME,
        )

        self.assertEqual(estimate.state, LocationState.UNKNOWN)
        self.assertIsNone(estimate.zone_id)
        self.assertIsNone(estimate.confidence)
        self.assertEqual(estimate.reason_codes, (ReasonCode.MODEL_NOT_READY,))

    def test_stale_gate_precedes_model_and_feature_gates(self) -> None:
        measurement = link_measurement(
            sequence=2,
            at=BASE_TIME - timedelta(seconds=31),
            band=WifiBand.BAND_5_GHZ,
            link_rate=200,
            rx_rate=180,
            tx_rate=160,
        )

        estimate = LocalizationEngine().estimate(
            device_id=DEVICE_ID,
            measurements=(measurement,),
            evaluated_at=BASE_TIME,
        )

        self.assertEqual(estimate.state, LocationState.STALE)
        self.assertIsNone(estimate.zone_id)
        self.assertIsNone(estimate.confidence)
        self.assertEqual(estimate.reason_codes, (ReasonCode.MEASUREMENT_STALE,))

    def test_calibrated_model_returns_best_zone_and_alternative(self) -> None:
        inference = fixture_window(
            zone_id=ZONE_OFFICE_ID,
            end=BASE_TIME,
            sequence_start=300,
            band=WifiBand.BAND_5_GHZ,
            rates=((198, 178, 158), (207, 184, 164), (203, 181, 161), (212, 188, 168)),
        )

        estimate = LocalizationEngine(model_store=calibrated_store()).estimate(
            device_id=DEVICE_ID,
            measurements=inference.measurements,
            evaluated_at=BASE_TIME,
        )

        self.assertEqual(estimate.state, LocationState.LOCATED)
        self.assertEqual(estimate.zone_id, ZONE_OFFICE_ID)
        self.assertIsNotNone(estimate.confidence)
        self.assertGreaterEqual(estimate.confidence, 0.65)
        self.assertEqual(estimate.method, "link_fingerprint_v1")
        self.assertEqual(len(estimate.alternatives), 1)
        self.assertEqual(estimate.alternatives[0].zone_id, ZONE_KITCHEN_ID)

    def test_low_separation_keeps_best_zone_and_marks_low_confidence(self) -> None:
        office_window = fixture_window(
            zone_id=ZONE_OFFICE_ID,
            end=BASE_TIME - timedelta(minutes=2),
            sequence_start=400,
            band=WifiBand.BAND_5_GHZ,
            rates=((200, 180, 160),) * 4,
        )
        kitchen_window = fixture_window(
            zone_id=ZONE_KITCHEN_ID,
            end=BASE_TIME - timedelta(minutes=1),
            sequence_start=500,
            band=WifiBand.BAND_5_GHZ,
            rates=((40, 20, 0),) * 4,
        )
        store = InMemoryModelStore()
        LinkFingerprintCalibrator().calibrate_and_save(
            device_id=DEVICE_ID,
            windows=(office_window, kitchen_window),
            model_store=store,
        )
        midpoint = fixture_window(
            zone_id=ZONE_OFFICE_ID,
            end=BASE_TIME,
            sequence_start=600,
            band=WifiBand.BAND_5_GHZ,
            rates=((120, 100, 80),) * 4,
        )

        estimate = LocalizationEngine(model_store=store).estimate(
            device_id=DEVICE_ID,
            measurements=midpoint.measurements,
            evaluated_at=BASE_TIME,
        )

        self.assertEqual(estimate.state, LocationState.LOCATED)
        self.assertEqual(estimate.zone_id, ZONE_OFFICE_ID)
        self.assertAlmostEqual(estimate.confidence, 0.5)
        self.assertIn(ReasonCode.LOW_CONFIDENCE, estimate.reason_codes)

    def test_calibrated_model_reports_unavailable_current_fingerprint(self) -> None:
        measurement = MeasurementV1(
            measurement_id=UUID("00000000-0000-0000-0001-000000000700"),
            device_id=DEVICE_ID,
            source_id="router:test-fixture",
            observed_at=BASE_TIME,
            signals=(),
        )

        estimate = LocalizationEngine(model_store=calibrated_store()).estimate(
            device_id=DEVICE_ID,
            measurements=(measurement,),
            evaluated_at=BASE_TIME,
        )

        self.assertEqual(estimate.state, LocationState.UNKNOWN)
        self.assertIsNone(estimate.zone_id)
        self.assertIsNone(estimate.confidence)
        self.assertEqual(
            estimate.reason_codes,
            (ReasonCode.LINK_FINGERPRINT_UNAVAILABLE,),
        )

    def test_calibration_rejects_one_zone(self) -> None:
        only_window = fixture_window(
            zone_id=ZONE_OFFICE_ID,
            end=BASE_TIME,
            sequence_start=800,
            band=WifiBand.BAND_5_GHZ,
            rates=((200, 180, 160), (205, 182, 162), (210, 185, 165), (215, 190, 170)),
        )

        with self.assertRaisesRegex(ValueError, "at least two zones"):
            LinkFingerprintCalibrator().calibrate(
                device_id=DEVICE_ID,
                windows=(only_window,),
            )
