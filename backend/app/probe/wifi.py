"""This computer's own Wi-Fi view: the access point it is connected to and the
other access points its card can hear.

Everything here is the machine reading its own radio through `netsh wlan`. It
needs no administrator rights, no monitor mode and no access to the network
itself, and it never contacts another device - which is why it is the one
measurement that is acceptable on a network that is not the user's (a school's
eduroam, a hotel). It localizes only this computer.

Windows prints these tables in the system language, so parsing is by shape (MAC
addresses, `NN%`, `-NN` dBm, `5 GHz`) rather than by labels, exactly as `arp.py`
does it. Where a label would be ambiguous the order Windows prints the fields in
is used instead.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import sys
from typing import Final

from app.probe.process import run_text
from app.schemas.common import normalize_mac

_MAC: Final = r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}"
_LINE: Final = re.compile(r"^\s*(?P<key>[^:\n]+?)\s*:\s*(?P<value>.*?)\s*$", re.MULTILINE)
_MAC_VALUE: Final = re.compile(rf"^{_MAC}$", re.IGNORECASE)
_PERCENT: Final = re.compile(r"^(?P<pct>\d{1,3})\s*%$")
_DBM: Final = re.compile(r"^(?P<dbm>-\d{2,3})(?:\s*dBm)?$", re.IGNORECASE)
_BAND: Final = re.compile(r"^(?P<ghz>2\.4|5|6)\s*GHz$", re.IGNORECASE)
_INTEGER: Final = re.compile(r"^\d{1,4}$")
_NUMBER: Final = re.compile(r"^\d{1,5}(?:[.,]\d+)?$")
_SSID_HEADER: Final = re.compile(r"^\s*SSID\s+\d+\s*:\s*(?P<ssid>.*?)\s*$", re.MULTILINE)
_BSSID_HEADER: Final = re.compile(rf"^\s*[^:\n]*\d+\s*:\s*(?P<mac>{_MAC})\s*$", re.IGNORECASE)

# A hearing floor for "this access point is not in range". Weaker than any
# signal a card reports, so a missing AP and a very weak one stay ordered.
NO_SIGNAL_DBM: Final = -100.0


@dataclass(frozen=True, slots=True)
class OwnLink:
    """The access point this computer is associated with right now."""

    bssid: str
    rssi_dbm: float
    band: str | None = None
    channel: int | None = None
    rx_rate_mbps: float | None = None
    tx_rate_mbps: float | None = None
    ssid: str | None = None
    # This computer's own radio address: the stable identity of the one device
    # an own-device network localizes.
    adapter_mac: str | None = None


@dataclass(frozen=True, slots=True)
class AccessPoint:
    bssid: str
    rssi_dbm: float
    ssid: str | None = None
    band: str | None = None
    channel: int | None = None


@dataclass(frozen=True, slots=True)
class WifiScan:
    link: OwnLink | None
    access_points: tuple[AccessPoint, ...]

    def readings(self) -> dict[str, float]:
        """BSSID -> dBm for everything heard, the connected AP included."""
        found = {ap.bssid: ap.rssi_dbm for ap in self.access_points}
        if self.link is not None:
            # The link value comes from the live association and is fresher
            # than the scan list, which Windows caches for a few seconds.
            found[self.link.bssid] = self.link.rssi_dbm
        return found


def percent_to_dbm(percent: int) -> float:
    """Windows' documented quality mapping: 0 % is -100 dBm, 100 % is -50 dBm."""
    return min(100, max(0, percent)) / 2 - 100.0


def _band_from_ghz(ghz: str) -> str:
    return {"2.4": "2.4GHz", "5": "5GHz", "6": "6GHz"}[ghz]


def _band_from_channel(channel: int) -> str:
    # 6 GHz reuses channel numbers 1-233, so a bare number cannot tell it apart
    # from 5 GHz; the explicit band line wins whenever Windows prints one.
    return "2.4GHz" if channel <= 14 else "5GHz"


def parse_interface(output: str) -> OwnLink | None:
    """The connected link from `netsh wlan show interfaces`, or None if the card
    is not associated.

    The adapter's own hardware address is printed first and the access point's
    BSSID second, so a disconnected card (one MAC) yields None.
    """
    macs: list[str] = []
    ssid: str | None = None
    rssi: float | None = None
    percent: int | None = None
    band: str | None = None
    # Whole numbers printed after the BSSID, in Windows' order: channel, then the
    # receive and transmit rates.
    numbers: list[str] = []

    for match in _LINE.finditer(output):
        key, value = match["key"], match["value"]
        if _MAC_VALUE.match(value):
            macs.append(value)
            continue
        if not macs or len(macs) < 2:
            if key.strip().upper() == "SSID" and value:
                ssid = value
            continue
        if key.strip().upper() == "SSID" and value:
            ssid = value
        elif (hit := _DBM.match(value)) is not None:
            rssi = float(hit["dbm"])
        elif (hit := _PERCENT.match(value)) is not None:
            percent = int(hit["pct"])
        elif (hit := _BAND.match(value)) is not None:
            band = _band_from_ghz(hit["ghz"])
        elif _NUMBER.match(value):
            numbers.append(value)

    if len(macs) < 2:
        return None
    if rssi is None:
        if percent is None:
            return None
        rssi = percent_to_dbm(percent)

    channel = int(numbers[0]) if numbers and _INTEGER.match(numbers[0]) else None
    if band is None and channel is not None:
        band = _band_from_channel(channel)

    def rate(index: int) -> float | None:
        if len(numbers) <= index:
            return None
        return float(numbers[index].replace(",", "."))

    return OwnLink(
        bssid=normalize_mac(macs[1]),
        rssi_dbm=rssi,
        band=band,
        channel=channel,
        rx_rate_mbps=rate(1),
        tx_rate_mbps=rate(2),
        ssid=ssid,
        adapter_mac=normalize_mac(macs[0]),
    )


def parse_scan(output: str) -> tuple[AccessPoint, ...]:
    """Every access point in `netsh wlan show networks mode=bssid`.

    The same AP can appear under several SSIDs; the strongest reading is kept.
    """
    found: dict[str, AccessPoint] = {}
    ssid: str | None = None
    current: dict | None = None

    def flush() -> None:
        nonlocal current
        if current is not None and current.get("rssi_dbm") is not None:
            ap = AccessPoint(
                bssid=current["bssid"],
                rssi_dbm=current["rssi_dbm"],
                ssid=ssid_of_current,
                band=current.get("band"),
                channel=current.get("channel"),
            )
            known = found.get(ap.bssid)
            if known is None or ap.rssi_dbm > known.rssi_dbm:
                found[ap.bssid] = ap
        current = None

    ssid_of_current: str | None = None
    for line in output.splitlines():
        header = _SSID_HEADER.match(line)
        if header is not None:
            flush()
            ssid = header["ssid"] or None
            continue
        bssid = _BSSID_HEADER.match(line)
        if bssid is not None:
            flush()
            try:
                current = {"bssid": normalize_mac(bssid["mac"])}
            except ValueError:
                current = None
            ssid_of_current = ssid
            continue
        if current is None:
            continue
        pair = _LINE.match(line)
        if pair is None:
            continue
        value = pair["value"]
        if (hit := _PERCENT.match(value)) is not None:
            current["rssi_dbm"] = percent_to_dbm(int(hit["pct"]))
        elif (hit := _DBM.match(value)) is not None:
            current["rssi_dbm"] = float(hit["dbm"])
        elif (hit := _BAND.match(value)) is not None:
            current["band"] = _band_from_ghz(hit["ghz"])
        elif _INTEGER.match(value) and "channel" not in current:
            current["channel"] = int(value)
    flush()
    return tuple(found.values())


def interface_command() -> list[str]:
    return ["netsh", "wlan", "show", "interfaces"]


def scan_command() -> list[str]:
    return ["netsh", "wlan", "show", "networks", "mode=bssid"]


async def read_wifi_scan(*, timeout_seconds: float = 10.0) -> WifiScan | None:
    """This computer's Wi-Fi view, or None where it cannot be read (not Windows,
    no Wi-Fi card, Location services off). Never raises."""
    if sys.platform != "win32":
        return None
    interfaces = await run_text(interface_command(), timeout_seconds=timeout_seconds)
    link = parse_interface(interfaces) if interfaces else None
    scan = await run_text(scan_command(), timeout_seconds=timeout_seconds)
    access_points = parse_scan(scan) if scan else ()
    if link is None and not access_points:
        return None
    return WifiScan(link=link, access_points=access_points)
