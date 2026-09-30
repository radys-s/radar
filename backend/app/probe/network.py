"""Identify which network this computer is on.

A network is recognised by its default gateway's MAC address: unlike an SSID or a
`192.168.1.x` subnet, it is not shared by every home router in the world, and it
does not change when the router's name does. Everything here is read-only
questions about this machine's own routing and ARP tables.

Parsing is by shape (IPv4 and MAC patterns) rather than by localized words, for
the same reason `arp.py` does it - Windows prints these tables in the system
language.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from ipaddress import AddressValueError, IPv4Address
from typing import Final

from app.probe.arp import parse_arp_table, read_arp_output
from app.probe.ping import ping_host
from app.probe.process import run_text

_IPV4: Final = r"\d{1,3}(?:\.\d{1,3}){3}"

# Windows `route print -4`: destination, netmask, gateway, interface, metric.
# "On-link" gateways are not IPv4, so those rows simply do not match.
_WINDOWS_ROW: Final = re.compile(
    rf"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(?P<gateway>{_IPV4})\s+(?P<interface>{_IPV4})\s+(?P<metric>\d+)\s*$",
    re.MULTILINE,
)
# Linux `ip route show default`: "default via 192.168.1.1 dev wlan0 ... metric 600".
_LINUX_ROW: Final = re.compile(
    rf"^default\s+via\s+(?P<gateway>{_IPV4})\b(?P<rest>.*)$", re.MULTILINE
)
_LINUX_METRIC: Final = re.compile(r"\bmetric\s+(?P<metric>\d+)")
# macOS `route -n get default`.
_MACOS_ROW: Final = re.compile(rf"^\s*gateway:\s*(?P<gateway>{_IPV4})\s*$", re.MULTILINE)
# Windows `arp -a` starts each adapter with "Interface: 192.168.1.50 --- 0x12".
_ARP_INTERFACE: Final = re.compile(rf"^\s*\S+:\s*(?P<ip>{_IPV4})\s+---", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class DefaultRoute:
    gateway_ip: str
    interface_ip: str | None = None


@dataclass(frozen=True, slots=True)
class DetectedNetwork:
    gateway_mac: str
    gateway_ip: str


def _valid_gateway(text: str) -> bool:
    try:
        address = IPv4Address(text)
    except AddressValueError:
        return False
    return not (address.is_unspecified or address.is_loopback or address.is_multicast)


def parse_default_route(output: str, platform: str | None = None) -> DefaultRoute | None:
    """The route the machine would use to leave the local network.

    With several default routes (Wi-Fi plus Ethernet, or a VPN) the lowest metric
    wins, which is the one the operating system itself prefers.
    """
    platform = platform or sys.platform
    candidates: list[tuple[int, DefaultRoute]] = []

    if platform == "win32":
        for match in _WINDOWS_ROW.finditer(output):
            if _valid_gateway(match["gateway"]):
                candidates.append(
                    (int(match["metric"]), DefaultRoute(match["gateway"], match["interface"]))
                )
    elif platform == "darwin":
        for match in _MACOS_ROW.finditer(output):
            if _valid_gateway(match["gateway"]):
                candidates.append((0, DefaultRoute(match["gateway"])))
    else:
        for match in _LINUX_ROW.finditer(output):
            if not _valid_gateway(match["gateway"]):
                continue
            metric = _LINUX_METRIC.search(match["rest"])
            candidates.append((int(metric["metric"]) if metric else 0, DefaultRoute(match["gateway"])))

    if not candidates:
        return None
    return min(candidates, key=lambda item: item[0])[1]


def route_command(platform: str | None = None) -> list[str]:
    platform = platform or sys.platform
    if platform == "win32":
        return ["route", "print", "-4"]
    if platform == "darwin":
        return ["route", "-n", "get", "default"]
    return ["ip", "route", "show", "default"]


def gateway_mac_from_arp(output: str, route: DefaultRoute) -> str | None:
    """MAC of the gateway, taken from the adapter the default route leaves through.

    Two adapters on different networks can both use `192.168.1.1`; on Windows the
    table is split per adapter, so the section for this route's own interface is
    preferred over a match anywhere in the table.
    """
    sections = list(_ARP_INTERFACE.finditer(output))
    scopes: list[str] = []
    if route.interface_ip is not None:
        for index, header in enumerate(sections):
            if header["ip"] == route.interface_ip:
                end = sections[index + 1].start() if index + 1 < len(sections) else len(output)
                scopes.append(output[header.start():end])
    scopes.append(output)

    for scope in scopes:
        for neighbour in parse_arp_table(scope):
            if neighbour.ip == route.gateway_ip:
                return neighbour.mac
    return None


async def detect_network() -> DetectedNetwork | None:
    """The network this computer is on now, or None if it cannot be determined.

    None is a real answer - no route, a VPN hiding the gateway, an unreadable
    table - and callers treat it as "do not measure", not as an error.
    """
    output = await run_text(route_command())
    route = parse_default_route(output) if output else None
    if route is None:
        return None

    table = await read_arp_output()
    mac = gateway_mac_from_arp(table, route) if table else None
    if mac is None:
        # Just connected: the gateway is not in the ARP cache until something
        # has spoken to it, and one ping is enough to put it there.
        await ping_host(route.gateway_ip, count=1, payload_bytes=32, timeout_ms=1000)
        table = await read_arp_output()
        mac = gateway_mac_from_arp(table, route) if table else None

    if mac is None:
        return None
    return DetectedNetwork(gateway_mac=mac, gateway_ip=route.gateway_ip)
