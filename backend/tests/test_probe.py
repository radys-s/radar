"""Ping parsing has to survive localized output and its own summary block."""

from __future__ import annotations

import pytest

from app.probe.ping import PingResult, parse_reply_latency_ms, summarize

# Captured verbatim from the machine this runs on.
WINDOWS_REPLY = """
Pinging 192.168.1.1 with 1400 bytes of data:
Reply from 192.168.1.1: bytes=1400 time=2ms TTL=64

Ping statistics for 192.168.1.1:
    Packets: Sent = 1, Received = 1, Lost = 0 (0% loss),
Approximate round trip times in milli-seconds:
    Minimum = 2ms, Maximum = 2ms, Average = 2ms
"""

WINDOWS_TIMEOUT = """
Pinging 192.168.1.253 with 32 bytes of data:
Request timed out.

Ping statistics for 192.168.1.253:
    Packets: Sent = 1, Received = 0, Lost = 1 (100% loss),
"""

CZECH_REPLY = """
Příkaz PING na 192.168.1.1 s délkou 1400 bajtů:
Odpověď od 192.168.1.1: bajty=1400 čas=3ms TTL=64

Statistika ping pro 192.168.1.1:
    Pakety: Odeslané = 1, Přijaté = 1, Ztracené = 0 (ztráta 0%),
Přibližná doba do přijetí odezvy v milisekundách:
    Minimum = 3ms, Maximum = 3ms, Průměr = 3ms
"""


def test_parses_the_reply_and_ignores_the_summary_block() -> None:
    """The summary names three more millisecond values on one line; counting
    those as replies would silently turn the loss ratio into nonsense."""
    assert parse_reply_latency_ms(WINDOWS_REPLY, host="192.168.1.1") == 2.0


def test_parses_a_czech_reply() -> None:
    assert parse_reply_latency_ms(CZECH_REPLY, host="192.168.1.1") == 3.0


def test_a_timeout_is_not_a_reply() -> None:
    assert parse_reply_latency_ms(WINDOWS_TIMEOUT, host="192.168.1.253") is None


def test_sub_millisecond_replies_are_read() -> None:
    line = "Reply from 10.0.0.1: bytes=32 time<1ms TTL=128"
    assert parse_reply_latency_ms(line, host="10.0.0.1") == 1.0


def test_a_summary_alone_yields_no_reply() -> None:
    """Guards the exact regression: a statistics block with no echo reply."""
    summary = "    Minimum = 2ms, Maximum = 9ms, Average = 5ms"
    assert parse_reply_latency_ms(summary, host="192.168.1.1") is None


def test_decimal_comma_latency_is_accepted() -> None:
    line = "Odpoveď od 192.168.1.1: bajty=32 čas=1,5ms TTL=64"
    assert parse_reply_latency_ms(line, host="192.168.1.1") == 1.5


def test_summary_counts_losses_from_missing_replies() -> None:
    result = summarize("192.168.1.10", [2.0, None, 4.0, None])
    assert result.sent == 4
    assert result.received == 2
    assert result.rtt_ms == 3.0
    assert result.loss_ratio == 0.5
    assert result.reachable is True


def test_summary_of_a_fully_lost_probe() -> None:
    result = summarize("192.168.1.253", [None, None])
    assert result.received == 0
    assert result.rtt_ms is None
    assert result.rtt_jitter_ms is None
    assert result.loss_ratio == 1.0
    assert result.reachable is False


def test_summary_reports_zero_jitter_for_a_single_reply() -> None:
    result = summarize("192.168.1.10", [7.0])
    assert result.rtt_ms == 7.0
    assert result.rtt_jitter_ms == 0.0


def test_result_rejects_impossible_counts() -> None:
    with pytest.raises(ValueError):
        PingResult(
            host="192.168.1.10", sent=1, received=2,
            rtt_ms=1.0, rtt_jitter_ms=0.0, loss_ratio=0.0,
        )
