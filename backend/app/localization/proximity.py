"""Relative proximity of a device, expressed on a 0-100 scale.

This is deliberately *not* a distance. With a single access point there is no
way to turn link quality into metres, and pretending otherwise would invent a
number. What can be said honestly is where the current reading sits inside the
range this particular device has shown before: a phone reporting its best-ever
link is near the router, the same phone at its worst is far from it.

Because the reference is the device's own history, the scale is comparable over
time for one device and meaningless between two different devices.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Final, Literal, Sequence

from app.core.statistics import clamp, percentile

# Below this many historical readings the percentile reference is noise.
MINIMUM_HISTORY: Final = 8
# A reference range flatter than this cannot separate near from far.
MINIMUM_SPREAD: Final = 1e-6

ProximityBasis = Literal["link_rate", "rtt", "link_rate+rtt"]


@dataclass(frozen=True, slots=True)
class QualitySample:
    """One reading reduced to the quantities proximity is derived from."""

    rate_mbps: float | None = None
    rtt_ms: float | None = None
    loss_ratio: float | None = None

    @classmethod
    def from_rates(
        cls,
        *,
        link_rate_mbps: float | None,
        rx_rate_mbps: float | None,
        tx_rate_mbps: float | None,
        rtt_ms: float | None = None,
        loss_ratio: float | None = None,
    ) -> QualitySample:
        rates = [
            value
            for value in (link_rate_mbps, rx_rate_mbps, tx_rate_mbps)
            if value is not None
        ]
        return cls(
            rate_mbps=sum(rates) / len(rates) if rates else None,
            rtt_ms=rtt_ms,
            loss_ratio=loss_ratio,
        )


@dataclass(frozen=True, slots=True)
class ProximityV1:
    value: int
    basis: ProximityBasis

    def __post_init__(self) -> None:
        if not 0 <= self.value <= 100:
            raise ValueError("proximity must be between 0 and 100")


def _median_of(samples: Sequence[QualitySample], attribute: str) -> float | None:
    values = [
        value
        for value in (getattr(sample, attribute) for sample in samples)
        if value is not None
    ]
    return float(median(values)) if values else None


def _normalized(value: float, reference: Sequence[float], *, higher_is_closer: bool) -> float | None:
    if len(reference) < MINIMUM_HISTORY:
        return None
    low = percentile(reference, 0.05)
    high = percentile(reference, 0.95)
    if high - low < MINIMUM_SPREAD:
        return None
    position = clamp((value - low) / (high - low))
    return position if higher_is_closer else 1.0 - position


def proximity(
    current: Sequence[QualitySample],
    history: Sequence[QualitySample],
) -> ProximityV1 | None:
    """Place the current window inside the device's own historical range.

    Returns None whenever the history is too short or too flat to say anything -
    an unavailable answer is better than a fabricated one.
    """
    if not current:
        return None

    components: list[float] = []
    basis: list[str] = []

    current_rate = _median_of(current, "rate_mbps")
    if current_rate is not None:
        reference = [s.rate_mbps for s in history if s.rate_mbps is not None]
        scored = _normalized(current_rate, reference, higher_is_closer=True)
        if scored is not None:
            components.append(scored)
            basis.append("link_rate")

    current_rtt = _median_of(current, "rtt_ms")
    if current_rtt is not None:
        reference = [s.rtt_ms for s in history if s.rtt_ms is not None]
        scored = _normalized(current_rtt, reference, higher_is_closer=False)
        if scored is not None:
            components.append(scored)
            basis.append("rtt")

    if not components:
        return None

    score = sum(components) / len(components)
    # Dropped packets are a direct sign of a struggling path, so they pull the
    # score down regardless of what the surviving packets reported.
    current_loss = _median_of(current, "loss_ratio") or 0.0
    score *= 1.0 - clamp(current_loss)

    return ProximityV1(
        value=round(100 * clamp(score)),
        basis="+".join(basis),  # type: ignore[arg-type]
    )
