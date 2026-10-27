# BE550 Visible Client Collector

Manifest V3 doplněk nevolá router API. Teprve po explicitním kliknutí přečte běžnou viditelnou HTML tabulku na `http://192.168.1.1/webpages/*` a odešle snapshot na `http://127.0.0.1:8000/api/v1/snapshots` s `credentials: "omit"`.

## Instalace

1. Otevřete `chrome://extensions` a zapněte režim pro vývojáře.
2. Zvolte **Načíst rozbalené** a vyberte `C:\Users\tomas\Documents\ChatGPT\wifi\collector-extension`.
3. Zkopírujte ID doplňku a nastavte backend proměnnou `WIFI_CHROME_EXTENSION_ORIGIN=chrome-extension://<ID>`.
4. Restartujte backend, otevřete přihlášené GUI routeru a ručně přejděte na viditelný seznam klientů.
5. Pro běžnou historii klikněte na **Odeslat jeden snapshot**.
6. Pro kalibraci rozbalte u cílového zařízení **Více**.
7. V doplňku klikněte na **Načíst viditelná zařízení**. Tento krok pouze přečte viditelný DOM a nic neodešle.
8. Vyberte přesně stejné cílové zařízení jako v kalibračním průvodci Radaru.
9. Klikněte na **Nasbírat kalibraci (4× / 15 s)**.

Doplněk před každým ze čtyř snapshotů znovu ověří vybranou MAC a její vlastní Tx/Rx hodnoty. Rozbalený detail jiného klienta tedy nemůže omylem potvrdit kalibraci cílového zařízení.

Parser podporuje ověřenou strukturu BE550 v2: hlavní řádek zařízení a rozbalený detail `Tx/Rx rychlost (Mb/s)` + `Trvání`. Okamžitý provoz z hlavní tabulky se záměrně nepoužívá jako linková rychlost. Pokud GUI po aktualizaci použije jinou strukturu, parser bezpečně skončí chybou a nic neodešle.

## Adaptéry routerů

Každý model má vlastní soubor `parsers/<router>.js`, který se zaregistruje do `WifiCollectorAdapters` (`id`, `matches(location)`, `parse(document)`). `parsers/registry.js` vybere adaptér podle URL; když žádný nesedí nebo vrátí `null`, použije se obecný parser podle hlaviček sloupců. Nový router = nový soubor, přidat ho do `content_scripts` v `manifest.json` (a jeho URL do `matches` a `host_permissions`).

## Testy

```powershell
cd C:\Users\tomas\Documents\ChatGPT\wifi\collector-extension
npm.cmd test
```
