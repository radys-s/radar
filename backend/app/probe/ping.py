"""Active ICMP probing of devices on the local network.

The router only reports negotiated Tx/Rx rates, and those only move while the
device is actually transmitting. Pinging a device does double duty: it keeps
rate adaptation awake so the reported rate stops being stale, and the round trip
itself carries information about the link that the rate alone does not, because
a weak path retransmits and that shows up as latency, jitter and loss.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from statistics import median
import sys
from typing import Final, Sequence

from app.core.statistics import interquartile_range

# One packet per invocation. Parsing a multi-packet run is deceptively hard:
# the trailing summary ("Minimum = 2ms, Maximum = 2ms, Average = 2ms") also
# contains millisecond values, so a naive scan counts three phantom replies for
# every real one and the loss ratio silently becomes nonsense. With a single
# packet per call there is at most one reply line and loss is simply the share
# of calls that produced no reply.
PACKETS_PER_INVOCATION: Final = 1

# Matches "time=2ms", "čas=2ms", "Zeit<1ms" - the unit and the =/< separator are
# stable across Windows locales even though the label word is not.
_LATENCY: Final = re.compile(r"[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE)
# "TTL" stays an untranslated acronym in every Windows locale.
_TTL: Final = re.compile(r"ttl\s*[=:]", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class PingResult:
    host: str
    sent: int
    received: int
    rtt_ms: float | None
    rtt_jitter_ms: float | None
    loss_ratio: float

    def __post_init__(self) -> None:
        if self.sent < 0 or self.received < 0:
            raise ValueError("packet counts must be non-negative")
        if self.received > self.sent:
            raise ValueError("received cannot exceed sent")
        if not 0.0 <= self.loss_ratio <= 1.0:
            raise ValueError("loss_ratio must be between 0 and 1")

    @property
    def reachable(self) -> bool:
        return self.received > 0


def parse_reply_latency_ms(output: str, *, host: str) -> float | None:
    """Return the round trip of a single-packet ping, or None when it was lost.

    A line only counts as a reply when it carries a latency value *and* is
    identifiable as an echo reply - either by the TTL field or by naming the
    host. That deliberately excludes the localized statistics block, whose
    Minimum/Maximum/Average line would otherwise be mistaken for extra replies.
    """
    needle = host.strip().lower()
    for line in output.splitlines():
        match = _LATENCY.search(line)
        if match is None:
            continue
        lowered = line.lower()
        if not (_TTL.search(line) or (needle and needle in lowered)):
            continue
        return float(match.group(1).replace(",", "."))
    return None


def _command(host: str, *, payload_bytes: int, timeout_ms: int) -> list[str]:
    if sys.platform == "win32":
        return [
            "ping", "-n", str(PACKETS_PER_INVOCATION),
            "-w", str(timeout_ms),
            "-l", str(payload_bytes),
            host,
        ]
    # BSD/macOS ping takes -W in milliseconds, Linux in seconds; one whole
    # second is the smallest value both accept without surprises.
    timeout_seconds = max(1, round(timeout_ms / 1000))
    return [
        "ping", "-c", str(PACKETS_PER_INVOCATION),
        "-W", str(timeout_seconds),
        "-s", str(payload_bytes),
        host,
    ]


async def _single_ping(host: str, *, payload_bytes: int, timeout_ms: int) -> float | None:
    try:
        process = await asyncio.create_subprocess_exec(
            *_command(host, payload_bytes=payload_bytes, timeout_ms=timeout_ms),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except (OSError, ValueError):
        return None

    # A hung ping must not wedge the probe loop; the wall clock budget is the
    # per-packet timeout plus room for process start-up.
    budget = timeout_ms / 1000 + 5.0
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=budget)
    except (asyncio.TimeoutError, TimeoutError):
        process.kill()
        await process.wait()
        return None

    return parse_reply_latency_ms(stdout.decode(errors="replace"), host=host)


def summarize(host: str, latencies: Sequence[float | None]) -> PingResult:
    replies = [value for value in latencies if value is not None]
    sent = len(latencies)
    return PingResult(
        host=host,
        sent=sent,
        received=len(replies),
        rtt_ms=float(median(replies)) if replies else None,
        rtt_jitter_ms=interquartile_range(replies) if len(replies) >= 2 else (0.0 if replies else None),
        loss_ratio=0.0 if sent == 0 else 1.0 - len(replies) / sent,
    )


async def ping_host(
    host: str,
    *,
    count: int = 5,
    payload_bytes: int = 1400,
    timeout_ms: int = 1000,
) -> PingResult:
    """Send `count` single-packet pings back to back and summarize them.

    A large payload is deliberate: transmission time scales with payload over
    link rate, so a fat packet spreads a fast and a slow link further apart than
    Windows' one-millisecond reporting resolution otherwise allows.
    """
    if count < 1:
        raise ValueError("count must be positive")
    if payload_bytes < 0:
        raise ValueError("payload_bytes must be non-negative")
    if timeout_ms < 1:
        raise ValueError("timeout_ms must be positive")

    latencies: list[float | None] = []
    for _ in range(count):
        latencies.append(
            await _single_ping(host, payload_bytes=payload_bytes, timeout_ms=timeout_ms)
        )
    return summarize(host, latencies)
