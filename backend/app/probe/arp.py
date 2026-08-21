"""Discovery of neighbours from the machine's own ARP cache.

The router's client table needs a browser extension and a manual click, so until
someone does that Radar knows about nothing. The operating system already keeps a
list of the neighbours this machine has spoken to, and reading it is an ordinary
read-only query about our own device - no router API, no packet capture.

What it gives is a MAC and an address, nothing more: no band, no Tx/Rx rate. A
device discovered this way is therefore located purely from probe latency.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from ipaddress import AddressValueError, IPv4Address
import re
import sys
from typing import Final

from app.schemas.common import normalize_mac

# Matched by shape rather than by the word "dynamic", which is localized. Windows
# separates MAC octets with hyphens and Unix with colons; both are accepted.
_ENTRY: Final = re.compile(
    r"(?P<ip>\d{1,3}(?:\.\d{1,3}){3})\D+(?P<mac>(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2})",
    re.IGNORECASE,
)

BROADCAST_MAC: Final = "ff:ff:ff:ff:ff:ff"
EMPTY_MAC: Final = "00:00:00:00:00:00"
# IPv4 multicast maps onto MACs beginning 01:00:5e; those are groups, not devices.
MULTICAST_MAC_PREFIX: Final = "01:00:5e"


@dataclass(frozen=True, slots=True)
class Neighbour:
    mac: str
    ip: str


def _is_real_device(mac: str, ip: IPv4Address) -> bool:
    if mac in (BROADCAST_MAC, EMPTY_MAC) or mac.startswith(MULTICAST_MAC_PREFIX):
        return False
    if ip.is_multicast or ip.is_loopback or ip.is_unspecified:
        return False
    # x.x.x.255 is the broadcast address of a /24, which every home router uses.
    if int(ip) & 0xFF == 0xFF:
        return False
    return True


def parse_arp_table(output: str) -> tuple[Neighbour, ...]:
    """Extract real neighbours from `arp -a` output, in first-seen order."""
    found: dict[str, Neighbour] = {}
    for match in _ENTRY.finditer(output):
        try:
            ip = IPv4Address(match.group("ip"))
            mac = normalize_mac(match.group("mac"))
        except (AddressValueError, ValueError):
            continue
        if not _is_real_device(mac, ip):
            continue
        found.setdefault(mac, Neighbour(mac=mac, ip=str(ip)))
    return tuple(found.values())


async def discover(*, timeout_seconds: float = 10.0) -> tuple[Neighbour, ...]:
    """Read the local ARP cache. Returns empty on any failure - discovery is a
    convenience, and a missing or unreadable table must not break the probe."""
    command = ["arp", "-a"] if sys.platform == "win32" else ["arp", "-an"]
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except (OSError, ValueError):
        return ()

    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=timeout_seconds)
    except (asyncio.TimeoutError, TimeoutError):
        process.kill()
        await process.wait()
        return ()

    return parse_arp_table(stdout.decode(errors="replace"))
