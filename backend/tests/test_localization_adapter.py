from datetime import UTC, datetime, timedelta
from unittest import IsolatedAsyncioTestCase
from uuid import UUID

from app.adapters.localization_core import LinkFingerprintLocalizationAdapter
from app.localization import WifiBand
from app.ports.localization import CalibrationWindow, FingerprintMeasurement, LinkFingerprint


DEVICE_ID = "00000000-0000-0000-0000-000000000001"
ZONE_A = "00000000-0000-0000-0000-000000000101"
ZONE_B = "00000000-0000-0000-0000-000000000102"
BASE_TIME = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)


def measurement(sequence: int, observed_at: datetime, band: str, rate: float) -> FingerprintMeasurement:
    return FingerprintMeasurement(
        measurement_id=str(UUID(f"00000000-0000-0000-0001-{sequence:012d}")),
        source_id="router-visible-test",
        observed_at=observed_at,
        fingerprint=LinkFingerprint(
            band=band,
            link_rate_mbps=rate,
            rx_rate_mbps=rate - 10,
            tx_rate_mbps=rate - 20,
        ),
    )


def calibration_window(zone_id: str, sequence: int, end: datetime, band: str, rate: float) -> CalibrationWindow:
    return CalibrationWindow(
        zone_id=zone_id,
        window_end=end,
        measurements=tuple(
            measurement(sequence + index, end - timedelta(seconds=3 - index), band, rate + index)
            for index in range(4)
        ),
    )


class LocalizationAdapterTests(IsolatedAsyncioTestCase):
    async def test_maps_persisted_windows_to_link_fingerprint_core(self) -> None:
        windows = (
            calibration_window(ZONE_A, 100, BASE_TIME - timedelta(minutes=2), "5_ghz", 500),
            calibration_window(ZONE_B, 200, BASE_TIME - timedelta(minutes=1), "2.4_ghz", 50),
        )
        current = tuple(
            measurement(300 + index, BASE_TIME - timedelta(seconds=3 - index), "5_ghz", 502 + index)
            for index in range(4)
        )

        estimate = await LinkFingerprintLocalizationAdapter(
            stale_after_seconds=30, window_seconds=30
        ).estimate(
            device_id=DEVICE_ID,
            current_measurements=current,
            calibration_windows=windows,
            evaluated_at=BASE_TIME,
        )

        self.assertEqual(estimate.state, "located")
        self.assertEqual(estimate.zone_id, ZONE_A)
        self.assertEqual(estimate.method, "link_fingerprint_v1")
        self.assertIsNotNone(estimate.confidence)
        self.assertEqual(estimate.alternatives[0].zone_id, ZONE_B)

    def test_band_aliases_cover_collector_and_gui_values(self) -> None:
        """Collector posts canonical strings like "2.4_ghz"; the router GUI may
        show "2.4 GHz" or "5G". All of them must map, or the band feature is
        silently lost for that device."""
        expected = {
            WifiBand.BAND_2_4_GHZ: ("2.4_ghz", "2.4ghz", "2.4 GHz", "2.4G", "2.4"),
            WifiBand.BAND_5_GHZ: ("5_ghz", "5ghz", "5 GHz", "5G", "5", "5.0 GHz"),
            WifiBand.BAND_6_GHZ: ("6_ghz", "6ghz", "6 GHz", "6G", "6"),
        }
        for band, values in expected.items():
            for value in values:
                with self.subTest(value=value):
                    self.assertEqual(
                        LinkFingerprintLocalizationAdapter._band(value), band
                    )

        for value in (None, "", "wifi", "60ghz"):
            with self.subTest(value=value):
                self.assertIsNone(LinkFingerprintLocalizationAdapter._band(value))
