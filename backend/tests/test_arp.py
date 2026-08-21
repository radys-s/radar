"""ARP discovery must find real neighbours and refuse to invent devices.

Broadcast, multicast and placeholder entries all sit in the same table as real
hosts. Treating one of them as a device would put a phantom on the radar, so the
filtering is the part worth pinning down.
"""

from __future__ import annotations

from app.probe.arp import Neighbour, parse_arp_table

# Captured verbatim from the machine this runs on.
WINDOWS_TABLE = """
Interface: 192.168.1.24 --- 0xd
  Internet Address      Physical Address      Type
  192.168.1.1           02-00-00-00-00-01     dynamic
  192.168.1.21          76-e8-d5-13-3f-a9     dynamic
  192.168.1.111         8e-35-50-f2-36-49     dynamic
  192.168.1.218         e4-54-e8-d1-9c-9e     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
  239.255.255.250       01-00-5e-7f-ff-fa     static
"""

CZECH_TABLE = """
Rozhraní: 192.168.1.24 --- 0xd
  Internetová adresa    Fyzická adresa        Typ
  192.168.1.1           02-00-00-00-00-01     dynamický
  192.168.1.50          aa-bb-cc-dd-ee-ff     dynamický
"""

UNIX_TABLE = """
? (192.168.1.1) at 02:00:00:00:00:01 [ether] on wlan0
? (192.168.1.77) at a0:b1:c2:d3:e4:f5 [ether] on wlan0
? (192.168.1.90) at <incomplete> on wlan0
"""


def macs(output: str) -> list[str]:
    return [item.mac for item in parse_arp_table(output)]


def test_finds_every_real_neighbour() -> None:
    assert macs(WINDOWS_TABLE) == [
        "02:00:00:00:00:01",
        "76:e8:d5:13:3f:a9",
        "8e:35:50:f2:36:49",
        "e4:54:e8:d1:9c:9e",
    ]


def test_drops_the_broadcast_row() -> None:
    """x.x.x.255 with an all-ff MAC is the subnet broadcast, not a device."""
    assert "ff:ff:ff:ff:ff:ff" not in macs(WINDOWS_TABLE)


def test_drops_multicast_groups() -> None:
    found = macs(WINDOWS_TABLE)
    assert not any(mac.startswith("01:00:5e") for mac in found)


def test_reads_a_czech_table() -> None:
    """The type column is localized, so parsing must not depend on it."""
    assert macs(CZECH_TABLE) == ["02:00:00:00:00:01", "aa:bb:cc:dd:ee:ff"]


def test_reads_a_unix_table_and_skips_incomplete_entries() -> None:
    assert macs(UNIX_TABLE) == ["02:00:00:00:00:01", "a0:b1:c2:d3:e4:f5"]


def test_drops_an_all_zero_mac() -> None:
    table = "  192.168.1.99          00-00-00-00-00-00     invalid"
    assert parse_arp_table(table) == ()


def test_a_repeated_mac_is_reported_once() -> None:
    table = """
  192.168.1.10          aa-bb-cc-dd-ee-01     dynamic
  192.168.1.11          aa-bb-cc-dd-ee-01     dynamic
"""
    assert parse_arp_table(table) == (Neighbour(mac="aa:bb:cc:dd:ee:01", ip="192.168.1.10"),)


def test_empty_or_unreadable_output_yields_nothing() -> None:
    assert parse_arp_table("") == ()
    assert parse_arp_table("No ARP Entries Found.") == ()


def test_addresses_are_normalized_to_colon_form() -> None:
    """Hyphenated Windows MACs must match the colon form the database stores."""
    found = parse_arp_table("  192.168.1.7   AA-BB-CC-DD-EE-FF   dynamic")
    assert found == (Neighbour(mac="aa:bb:cc:dd:ee:ff", ip="192.168.1.7"),)
