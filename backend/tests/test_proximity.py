"""Proximity is a relative reading, and it must refuse to invent one."""

from __future__ import annotations

import pytest

from app.localization.proximity import (
    MINIMUM_HISTORY,
    ProximityV1,
    QualitySample,
    proximity,
)


def rate_history(values):
    return [QualitySample(rate_mbps=float(v)) for v in values]


def rtt_history(values):
    return [QualitySample(rtt_ms=float(v)) for v in values]


SPREAD = list(range(50, 50 + MINIMUM_HISTORY * 20, 10))


def test_a_strong_link_scores_higher_than_a_weak_one() -> None:
    history = rate_history(SPREAD)
    near = proximity(rate_history([max(SPREAD)]), history)
    far = proximity(rate_history([min(SPREAD)]), history)
    assert near is not None and far is not None
    assert near.value > far.value
    assert near.basis == "link_rate"


def test_low_latency_scores_higher_than_high_latency() -> None:
    history = rtt_history(SPREAD)
    near = proximity(rtt_history([min(SPREAD)]), history)
    far = proximity(rtt_history([max(SPREAD)]), history)
    assert near is not None and far is not None
    assert near.value > far.value, "lower round trip must mean closer"
    assert near.basis == "rtt"


def test_both_signals_are_reported_in_the_basis() -> None:
    history = [
        QualitySample(rate_mbps=float(value), rtt_ms=float(200 - value))
        for value in SPREAD
    ]
    result = proximity([QualitySample(rate_mbps=max(SPREAD), rtt_ms=10.0)], history)
    assert result is not None
    assert result.basis == "link_rate+rtt"


def test_flat_history_yields_no_number_instead_of_a_fake_one() -> None:
    history = rate_history([300.0] * (MINIMUM_HISTORY * 2))
    assert proximity(rate_history([300.0]), history) is None


def test_short_history_yields_no_number() -> None:
    history = rate_history(range(10, 10 + MINIMUM_HISTORY - 1))
    assert proximity(rate_history([50.0]), history) is None


def test_no_current_window_yields_no_number() -> None:
    assert proximity([], rate_history(SPREAD)) is None


def test_packet_loss_pulls_the_score_down() -> None:
    history = rate_history(SPREAD)
    clean = proximity([QualitySample(rate_mbps=max(SPREAD), loss_ratio=0.0)], history)
    lossy = proximity([QualitySample(rate_mbps=max(SPREAD), loss_ratio=0.5)], history)
    assert clean is not None and lossy is not None
    assert lossy.value < clean.value


def test_values_beyond_the_reference_range_are_clamped() -> None:
    history = rate_history(SPREAD)
    huge = proximity(rate_history([10_000.0]), history)
    tiny = proximity(rate_history([0.0]), history)
    assert huge is not None and huge.value == 100
    assert tiny is not None and tiny.value == 0


def test_proximity_rejects_an_out_of_range_value() -> None:
    with pytest.raises(ValueError):
        ProximityV1(value=101, basis="rtt")


def test_quality_sample_averages_the_available_rates() -> None:
    sample = QualitySample.from_rates(
        link_rate_mbps=None, rx_rate_mbps=100.0, tx_rate_mbps=200.0
    )
    assert sample.rate_mbps == 150.0


def test_quality_sample_without_any_rate_is_empty() -> None:
    sample = QualitySample.from_rates(
        link_rate_mbps=None, rx_rate_mbps=None, tx_rate_mbps=None, rtt_ms=4.0
    )
    assert sample.rate_mbps is None
    assert sample.rtt_ms == 4.0
