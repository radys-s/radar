# Progress log

Append-only deník velkých kroků. Aktuální stav viz `docs/ROADMAP.md`.

## Časová osa

| Datum čas | Okno/branch | Krok |
|---|---|---|
| 2026-10-27 | bidnej / `bidnej/eduroam-wifi-scan` | Vlastní Wi-Fi příznaky pro cizí sítě (eduroam), `wifi_scan_v1` |
| 2026-10-27 | bidnej / `bidnej/eduroam-wifi-scan` | Fáze 2: sloučení zařízení a „Jsem tady“ |

## 2026-10-27 — bidnej: Radar na eduroamu (`own_device`)

**Proč.** Na eduroamu (WPA2-Enterprise, izolace klientů, /16) vidí ARP jen bránu a pár hostů, takže metoda pingu nemá co měřit. Sondovat cizí zařízení na školní síti navíc odporuje pravidlu souhlasu v projektu. Obrácený přístup funguje: vlastní počítač hlásí, jaká AP vidí a jak silně.

**Co přistálo.**
- `backend/app/probe/wifi.py`: parsování `netsh wlan show interfaces` / `show networks mode=bssid` podle tvaru (MAC, dBm, %), ne podle lokalizovaných slov; `dBm = pct/2 - 100`.
- Migrace `0006`: `networks.scope` (`lan` | `own_device`), JSON `wifi_scan` u pozorování a kalibračních vzorků.
- Agent na `own_device` nikdy nevolá `targets()` ani `ping_host`; jedno pozorování za cyklus s MAC adaptéru.
- Příznaky: základních 22 sloupců + sloupec `wifi_<bssid>_dbm` pro každé známé AP, chybějící AP = -100 dBm. Stejný extraktor pro kalibraci i odhad.
- `POST /networks/{id}/trust` přijímá `scope`; `own_device` + `adopt_legacy` vrací 409.
- UI: tlačítko „Moje zařízení na cizí síti“ s vysvětlením, že nic jiného se neosloví.

**Ověření.** Backend 154 testů zelených, frontend 30 testů, ESLint a `npm run build` bez chyb. Backend lint (`ruff`) v prostředí není, neběžel.

**Co nefunguje / neověřeno.** Přesnost na skutečné škole neověřena. Živé zobrazení BSSID/RSSI na stránce Dosah chybí (potřebuje endpoint). Fáze 2 (identita přes náhodné MAC, tlačítko „jsem tady“, registr adaptérů routerů) se nedělala.

**Další krok.** Na škole potvrdit síť jako „Moje zařízení“, zkalibrovat 2–3 pokoje ×3 a přečíst `/api/v1/accuracy`; výsledek zapsat do ROADMAP.

## 2026-10-27 — bidnej: Fáze 2, identita zařízení a „Jsem tady“

**Proč.** Telefony střídají náhodnou MAC, takže jedno zařízení se rozpadne na víc a historie i kalibrace se tříští. Ruční kalibrace start/stop je navíc zdlouhavá.

**Co přistálo.**
- Sloučení zařízení: `devices.merged_into_id` (migrace `0007`), `POST /devices/{id}/merge`. Historie a kalibrace se přesunou na cíl, stará MAC se dál překládá na cíl, sloučené zařízení zmizí ze seznamu. Aktivní kalibrace zdroje se zruší, pokud cíl už jednu má. Duplicitní pozorování ze stejného snapshotu zůstane u skrytého zdroje.
- „Jsem tady“: `POST /calibrations/confirm` vytvoří hotovou relaci z pozorování posledních 30 s, která nesou signál (min. 4, jinak 422; 409 při běžící relaci). V UI tlačítko v průvodci kalibrací.

**Ověření.** Backend testy (sloučení 4, potvrzení 4, migrace) a frontend 32 testů zelené, ESLint a `tsc -b` bez chyb.

**Další krok.** Registr adaptérů routerů, stránka „Mapa sítě“, vzhled.
