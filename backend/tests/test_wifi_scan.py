from app.probe.wifi import (
    NO_SIGNAL_DBM,
    AccessPoint,
    OwnLink,
    WifiScan,
    parse_interface,
    parse_scan,
    percent_to_dbm,
)

INTERFACE_EN = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Intel(R) Wi-Fi 6 AX201 160MHz
    GUID                   : 1b3f2c0e-aaaa-bbbb-cccc-0123456789ab
    Physical address       : 10:2e:00:11:22:33
    State                  : connected
    SSID                   : eduroam
    BSSID                  : a4:88:73:c0:de:01
    Network type           : Infrastructure
    Radio type             : 802.11ac
    Authentication         : WPA2-Enterprise
    Cipher                 : CCMP
    Band                   : 5 GHz
    Channel                : 36
    Receive rate (Mbps)    : 866.7
    Transmit rate (Mbps)   : 780
    Signal                 : 98%
    Profile                : eduroam
    Rssi                   : -49
"""

INTERFACE_CZ = """
V systému je 1 rozhraní:

    Název                  : Wi-Fi
    Popis                  : Intel(R) Wi-Fi 6 AX201 160MHz
    GUID                   : 1b3f2c0e-aaaa-bbbb-cccc-0123456789ab
    Fyzická adresa         : 10-2e-00-11-22-33
    Stav                   : připojeno
    SSID                   : eduroam
    BSSID                  : a4-88-73-c0-de-01
    Typ sítě               : Infrastruktura
    Typ rádia              : 802.11n
    Ověřování              : WPA2-Enterprise
    Šifra                  : CCMP
    Kanál                  : 6
    Rychlost příjmu (Mb/s) : 144,4
    Rychlost přenosu (Mb/s): 144,4
    Signál                 : 70%
    Profil                 : eduroam
"""

INTERFACE_DISCONNECTED = """
    Name                   : Wi-Fi
    Physical address       : 10:2e:00:11:22:33
    State                  : disconnected
"""

SCAN_EN = """
Interface name : Wi-Fi
There are 3 networks currently visible.

SSID 1 : eduroam
    Network type            : Infrastructure
    Authentication          : WPA2-Enterprise
    Encryption              : CCMP
    BSSID 1                 : a4:88:73:c0:de:01
         Signal             : 98%
         Radio type         : 802.11ac
         Band               : 5 GHz
         Channel            : 36
    BSSID 2                 : a4:88:73:c0:de:02
         Signal             : 60%
         Radio type         : 802.11n
         Band               : 2.4 GHz
         Channel            : 6

SSID 2 : guest
    Network type            : Infrastructure
    BSSID 1                 : a4:88:73:c0:de:01
         Signal             : 40%
         Band               : 5 GHz
         Channel            : 36
    BSSID 2                 : b8:27:eb:00:00:09
         Signal             : 20%
         Channel            : 11
"""

SCAN_CZ = """
Název rozhraní : Wi-Fi
Aktuálně je viditelných 1 sítí.

SSID 1 : eduroam
    Typ sítě                : Infrastruktura
    BSSID 1                 : A4-88-73-C0-DE-02
         Signál             : 64%
         Typ rádia          : 802.11n
         Kanál              : 6
"""


def test_percent_maps_to_dbm_with_documented_endpoints() -> None:
    assert percent_to_dbm(0) == -100.0
    assert percent_to_dbm(100) == -50.0
    assert percent_to_dbm(60) == -70.0
    assert percent_to_dbm(250) == -50.0


def test_interface_english_prefers_rssi_over_percent() -> None:
    link = parse_interface(INTERFACE_EN)
    assert link == OwnLink(
        bssid="a4:88:73:c0:de:01",
        rssi_dbm=-49.0,
        band="5GHz",
        channel=36,
        rx_rate_mbps=866.7,
        tx_rate_mbps=780.0,
        ssid="eduroam",
        adapter_mac="10:2e:00:11:22:33",
    )


def test_interface_czech_uses_percent_and_decimal_comma() -> None:
    link = parse_interface(INTERFACE_CZ)
    assert link is not None
    assert link.bssid == "a4:88:73:c0:de:01"
    assert link.rssi_dbm == -65.0
    assert link.channel == 6
    assert link.band == "2.4GHz"
    assert link.rx_rate_mbps == 144.4


def test_disconnected_card_has_no_link() -> None:
    assert parse_interface(INTERFACE_DISCONNECTED) is None
    assert parse_interface("") is None


def test_scan_lists_every_bssid_and_keeps_the_strongest_duplicate() -> None:
    by_bssid = {ap.bssid: ap for ap in parse_scan(SCAN_EN)}
    assert set(by_bssid) == {"a4:88:73:c0:de:01", "a4:88:73:c0:de:02", "b8:27:eb:00:00:09"}
    # Same AP under eduroam (98 %) and guest (40 %): the stronger one wins.
    assert by_bssid["a4:88:73:c0:de:01"].rssi_dbm == -51.0
    assert by_bssid["a4:88:73:c0:de:01"].ssid == "eduroam"
    assert by_bssid["a4:88:73:c0:de:02"].band == "2.4GHz"
    assert by_bssid["a4:88:73:c0:de:02"].channel == 6
    assert by_bssid["b8:27:eb:00:00:09"].rssi_dbm == -90.0


def test_scan_czech_labels_and_uppercase_dashed_mac() -> None:
    (ap,) = parse_scan(SCAN_CZ)
    assert ap == AccessPoint(
        bssid="a4:88:73:c0:de:02", rssi_dbm=-68.0, ssid="eduroam", band=None, channel=6
    )


def test_scan_of_garbage_is_empty() -> None:
    assert parse_scan("") == ()
    assert parse_scan("The Wireless AutoConfig Service (wlansvc) is not running.") == ()


def test_readings_prefer_the_live_link_value_over_the_cached_scan() -> None:
    link = OwnLink(bssid="a4:88:73:c0:de:01", rssi_dbm=-47.0)
    scan = WifiScan(
        link=link,
        access_points=(
            AccessPoint(bssid="a4:88:73:c0:de:01", rssi_dbm=-55.0),
            AccessPoint(bssid="a4:88:73:c0:de:02", rssi_dbm=-70.0),
        ),
    )
    assert scan.readings() == {"a4:88:73:c0:de:01": -47.0, "a4:88:73:c0:de:02": -70.0}
    assert NO_SIGNAL_DBM < -70.0
