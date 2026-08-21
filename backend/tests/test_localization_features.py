from datetime import datetime, timedelta, timezone
from unittest import TestCase
from uuid import UUID

from app.localization import (
    FeatureExtractionError,
    LinkFingerprintFeatureExtractor,
    MeasurementV1,
    ReasonCode,
    RssiFeatureExtractor,
    RssiSample,
    RssiSmoother,
    SignalV1,
    WifiBand,
)


# Explicit deterministic test fixtures; these are not product defaults or seed data.
DEVICE_ID = UUID("00000000-0000-0000-0000-000000000001")
BASE_TIME = datetime(2026, 8, 10, 12, 0, tzinfo=timezone.utc)


class SignalValidationTests(TestCase):
    def test_rssi_range_is_inclusive_and_strict(self) -> None:
        self.assertEqual(SignalV1.rssi(receiver_id="test", rssi_dbm=-110).rssi_dbm, -110)
        self.assertEqual(SignalV1.rssi(receiver_id="test", rssi_dbm=-10).rssi_dbm, -10)
        with self.assertRaises(ValueError):
            SignalV1.rssi(receiver_id="test", rssi_dbm=-110.01)
        with self.assertRaises(ValueError):
            SignalV1.rssi(receiver_id="test", rssi_dbm=-9.99)

    def test_link_rates_must_be_non_negative(self) -> None:
        with self.assertRaises(ValueError):
            SignalV1.link_fingerprint(
                receiver_id="test",
                band=WifiBand.BAND_5_GHZ,
                link_rate_mbps=-1,
                rx_rate_mbps=1,
                tx_rate_mbps=1,
            )


class RssiPipelineTests(TestCase):
    def test_median_of_last_five_then_time_weighted_ewma(self) -> None:
        samples = (
            RssiSample("receiver", BASE_TIME, -60),
            RssiSample("receiver", BASE_TIME + timedelta(seconds=8), -80),
            RssiSample("receiver", BASE_TIME + timedelta(seconds=16), -40),
        )

        smoothed = RssiSmoother().smooth(samples)

        self.assertAlmostEqual(smoothed[0].median_rssi_dbm, -60)
        self.assertAlmostEqual(smoothed[0].ewma_rssi_dbm, -60)
        self.assertAlmostEqual(smoothed[1].median_rssi_dbm, -70)
        self.assertAlmostEqual(smoothed[1].ewma_rssi_dbm, -65)
        self.assertAlmostEqual(smoothed[2].median_rssi_dbm, -60)
        self.assertAlmostEqual(smoothed[2].ewma_rssi_dbm, -62.5)

    def test_smoothing_restarts_after_gap_longer_than_thirty_seconds(self) -> None:
        samples = (
            RssiSample("receiver", BASE_TIME, -40),
            RssiSample("receiver", BASE_TIME + timedelta(seconds=31), -90),
        )

        smoothed = RssiSmoother().smooth(samples)

        self.assertAlmostEqual(smoothed[1].median_rssi_dbm, -90)
        self.assertAlmostEqual(smoothed[1].ewma_rssi_dbm, -90)

    def test_rssi_extractor_reports_unavailable(self) -> None:
        measurement = MeasurementV1(
            measurement_id=UUID("00000000-0000-0000-0001-000000000001"),
            device_id=DEVICE_ID,
            source_id="router:test-fixture",
            observed_at=BASE_TIME,
            signals=(),
        )

        with self.assertRaises(FeatureExtractionError) as context:
            RssiFeatureExtractor().extract(
                device_id=DEVICE_ID,
                measurements=(measurement,),
                window_end=BASE_TIME,
            )
        self.assertEqual(context.exception.reason_code, ReasonCode.RSSI_UNAVAILABLE)


class LinkFingerprintFeatureTests(TestCase):
    def test_numeric_features_use_median_iqr_and_missing_masks(self) -> None:
        measurements = tuple(
            MeasurementV1(
                measurement_id=UUID(f"00000000-0000-0000-0002-{index:012d}"),
                device_id=DEVICE_ID,
                source_id="router:test-fixture",
                observed_at=BASE_TIME - timedelta(seconds=5 * (3 - index)),
                signals=(
                    SignalV1.link_fingerprint(
                        receiver_id="router:test-fixture",
                        band=WifiBand.BAND_5_GHZ,
                        link_rate_mbps=value,
                        rx_rate_mbps=None,
                        tx_rate_mbps=value / 2,
                    ),
                ),
            )
            for index, value in enumerate((100.0, 110.0, 120.0, 130.0))
        )

        vector = LinkFingerprintFeatureExtractor().extract(
            device_id=DEVICE_ID,
            measurements=measurements,
            window_end=BASE_TIME,
        )
        features = vector.as_dict()

        self.assertEqual(features["link_rate_median"], 115.0)
        self.assertEqual(features["link_rate_iqr"], 15.0)
        self.assertIsNone(features["rx_rate_median"])
        self.assertEqual(features["rx_rate_missing"], 1.0)
        self.assertEqual(features["band_5_ghz"], 1.0)
        self.assertEqual(features["band_missing"], 0.0)

    def test_causal_window_requires_four_current_snapshots(self) -> None:
        measurements = tuple(
            MeasurementV1(
                measurement_id=UUID(f"00000000-0000-0000-0003-{index:012d}"),
                device_id=DEVICE_ID,
                source_id="router:test-fixture",
                observed_at=BASE_TIME - timedelta(seconds=seconds_ago),
                signals=(
                    SignalV1.link_fingerprint(
                        receiver_id="router:test-fixture",
                        band=WifiBand.BAND_5_GHZ,
                        link_rate_mbps=100,
                        rx_rate_mbps=90,
                        tx_rate_mbps=80,
                    ),
                ),
            )
            for index, seconds_ago in enumerate((40, 35, 10, 5, 0))
        )

        with self.assertRaises(FeatureExtractionError) as context:
            LinkFingerprintFeatureExtractor().extract(
                device_id=DEVICE_ID,
                measurements=measurements,
                window_end=BASE_TIME,
            )
        self.assertEqual(context.exception.reason_code, ReasonCode.INSUFFICIENT_SAMPLES)

