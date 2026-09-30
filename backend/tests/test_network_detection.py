"""Network identity comes from the default gateway, read out of localized tables.

The Windows samples are taken from real `route print` / `arp -a` output; the
Czech one matters because the words around the numbers change with the system
language while the numbers do not.
"""

from __future__ import annotations

import pytest

from app.probe import network as network_module
from app.probe.network import (
    DefaultRoute,
    DetectedNetwork,
    detect_network,
    gateway_mac_from_arp,
    parse_default_route,
)

WINDOWS_EN = """\
===========================================================================
IPv4 Route Table
===========================================================================
Active Routes:
Network Destination        Netmask          Gateway       Interface  Metric
          0.0.0.0          0.0.0.0      192.168.1.1    192.168.1.50     40
        127.0.0.0        255.0.0.0         On-link         127.0.0.1    331
      192.168.1.0    255.255.255.0         On-link      192.168.1.50    296
===========================================================================
"""

WINDOWS_CS = """\
Aktivní trasy:
Cíl v síti            Maska sítě      Brána    Rozhraní  Metrika
          0.0.0.0          0.0.0.0      192.168.1.1    192.168.1.50     40
        127.0.0.0        255.0.0.0    Připojeno na síť         127.0.0.1    331
"""

# Wi-Fi (metric 40) and a VPN adapter (metric 5): the VPN is what Windows prefers.
WINDOWS_VPN = """\
          0.0.0.0          0.0.0.0      192.168.1.1    192.168.1.50     40
          0.0.0.0          0.0.0.0        10.8.0.1        10.8.0.6      5
"""

LINUX = """\
default via 192.168.0.1 dev wlan0 proto dhcp metric 600
default via 10.0.0.1 dev eth0 proto dhcp metric 100
"""

MACOS = """\
   route to: default
destination: default
       mask: default
    gateway: 192.168.178.1
  interface: en0
"""


def test_windows_english_and_czech_read_the_same() -> None:
    expected = DefaultRoute("192.168.1.1", "192.168.1.50")
    assert parse_default_route(WINDOWS_EN, "win32") == expected
    assert parse_default_route(WINDOWS_CS, "win32") == expected


def test_lowest_metric_wins_when_a_vpn_adds_a_route() -> None:
    assert parse_default_route(WINDOWS_VPN, "win32") == DefaultRoute("10.8.0.1", "10.8.0.6")
    assert parse_default_route(LINUX, "linux") == DefaultRoute("10.0.0.1")


def test_macos_gateway() -> None:
    assert parse_default_route(MACOS, "darwin") == DefaultRoute("192.168.178.1")


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
def test_no_default_route_is_none_not_an_error(platform: str) -> None:
    assert parse_default_route("", platform) is None
    assert parse_default_route("Network unreachable\n", platform) is None


def test_on_link_gateway_is_not_a_gateway() -> None:
    row = "          0.0.0.0          0.0.0.0         On-link     192.168.1.50    296\n"
    assert parse_default_route(row, "win32") is None


ARP_TWO_ADAPTERS = """\
Interface: 192.168.1.50 --- 0x12
  Internet Address      Physical Address      Type
  192.168.1.1           02-00-00-00-00-01     dynamic
  192.168.1.21          76-e8-d5-13-3f-a9     dynamic

Interface: 192.168.1.77 --- 0x9
  Internet Address      Physical Address      Type
  192.168.1.1           aa-bb-cc-00-00-01     dynamic
"""


def test_gateway_mac_is_taken_from_the_routes_own_adapter() -> None:
    """Both adapters see a 192.168.1.1 - only one is the network we are on."""
    route = DefaultRoute("192.168.1.1", "192.168.1.77")
    assert gateway_mac_from_arp(ARP_TWO_ADAPTERS, route) == "aa:bb:cc:00:00:01"
    route = DefaultRoute("192.168.1.1", "192.168.1.50")
    assert gateway_mac_from_arp(ARP_TWO_ADAPTERS, route) == "02:00:00:00:00:01"


def test_gateway_mac_falls_back_to_the_whole_table_without_sections() -> None:
    table = "? (192.168.0.1) at 02:00:00:00:00:01 on en0 ifscope [ethernet]\n"
    assert gateway_mac_from_arp(table, DefaultRoute("192.168.0.1")) == "02:00:00:00:00:01"


def test_gateway_absent_from_arp_is_none() -> None:
    assert gateway_mac_from_arp(ARP_TWO_ADAPTERS, DefaultRoute("10.0.0.1", "192.168.1.50")) is None


@pytest.mark.asyncio
async def test_detection_pings_once_when_the_gateway_is_not_cached(monkeypatch) -> None:
    """Right after connecting the ARP cache is empty; one ping fills it."""
    tables = iter(["", "  192.168.1.1  02-00-00-00-00-01  dynamic\n"])
    pings: list[str] = []

    async def fake_run(command, **_):
        return WINDOWS_EN

    async def fake_arp(**_):
        return next(tables)

    async def fake_ping(host, **_):
        pings.append(host)

    monkeypatch.setattr(network_module, "run_text", fake_run)
    monkeypatch.setattr(network_module, "read_arp_output", fake_arp)
    monkeypatch.setattr(network_module, "ping_host", fake_ping)
    monkeypatch.setattr(network_module.sys, "platform", "win32")

    assert await detect_network() == DetectedNetwork("02:00:00:00:00:01", "192.168.1.1")
    assert pings == ["192.168.1.1"]


@pytest.mark.asyncio
async def test_detection_gives_up_quietly(monkeypatch) -> None:
    async def nothing(*_, **__):
        return None

    monkeypatch.setattr(network_module, "run_text", nothing)
    assert await detect_network() is None
