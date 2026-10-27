# Radar — stav a další postup

## Kde projekt je

Doma funguje: ARP objeví zařízení, ping každých 20 s měří odezvu, jitter a
ztrátovost, rozšíření doplní z BE550 pásmo a Tx/Rx. Z toho vznikne otisk
(22 čísel), který se porovná s kalibrovanými místnostmi, plus relativní
blízkost 0–100. 107 testů.

**Co ho váže na domácí síť:**

1. **Rozšíření umí jen BE550** — `manifest.json` má natvrdo `192.168.1.1`,
   `parser.js` rozumí jen DOMu TP-Linku.
2. **Databáze nezná pojem „síť".** Zařízení, zóny i kalibrace jsou globální —
   na cizí síti by se měření porovnávala s domácími místnostmi.
3. **Běží jako dva dev servery** (uvicorn + Vite). Backend neservíruje
   sestavený frontend, takže nasazení jinam je zbytečně složité.

**Fyzikální limit:** jeden měřicí bod (PC ↔ router). Dvě místnosti stejně
daleko od routeru nejdou rozlišit — tohle žádný algoritmus neopraví, jen další
měřicí bod.

## Fáze 1 — funguje na libovolné síti, zdarma

**Stav: hotovo.** Reálná zkouška na druhé síti zůstává na uživateli, až bude na cestách; přesnost zatím nemá na čem ukázat reálná čísla (v databázi nejsou žádné zóny ani kalibrace).

- **Profily sítí.** Tabulka `networks` klíčovaná MAC adresou brány (z
  existujícího `probe/arp.py`) + podsíť. `network_id` na zařízeních, zónách a
  kalibracích (migrace 0004). Agent každý cyklus pozná, na jaké síti je, a UI
  ukazuje jen data aktivní sítě.
- **Souhlas u nové sítě.** Na neznámé síti se nepinguje, dokud uživatel
  nepotvrdí „tohle je moje síť". Měřit se smí jen vlastní síť.
- **Režim jen s pingem jako plnohodnotný.** Rozšíření routeru je volitelný
  bonus, ne podmínka — a UI to tak má říkat.
- **Jeden port v produkci.** Backend servíruje `frontend/dist`, `Radar.exe`
  spouští jeden proces. Dev režim zůstává.
- **Stránka přesnosti.** Leave-one-session-out nad kalibračními daty →
  úspěšnost po místnostech a matice záměn. Bez ní se „funguje to" nedá doložit.

## Fáze 2 — lepší data z toho, co už je, zdarma

- **Identita zařízení přes náhodné MAC** (hotovo 2026-10-27) — spojení podle hostname, IP a ručně
  („tohle je stejný telefon"), ať historie přežije rotaci adresy.
- **Průběžné učení** (hotovo 2026-10-27) — tlačítko „ano, jsem tady" u živého odhadu přidá
  označený vzorek bez formální kalibrace.
- **Mesh / víc AP** — když router ukazuje, ke kterému AP je klient připojený,
  je to samo o sobě informace o místnosti.
- **Adaptéry routerů** (hotovo 2026-10-27) — `parsers/<router>.js` + registr. Další router = nový
  soubor, ne přepis.

## Fáze 3 — prolomit limit jednoho bodu (~200–500 Kč)

- **Druhý měřicí uzel** — software hotový (2026-10-20): registrace uzlu
  s klíčem (`POST /api/v1/probe-nodes`), ověření `X-Probe-Key`, serverový čas,
  seznam cílů, vlastní sloupce latence po uzlech, `GET /api/v1/accuracy?probe_nodes=off`
  jako srovnání bez uzlu a referenční klient `probe-node/node.py`.
  **Zbývá ověřit, jestli uzel vůbec pomáhá.** Wi-Fi uzel pinguje telefon přes
  router, takže jeho odezva může být skoro stejná jako odezva z PC. Hardware se
  nekupuje, dokud pokus neukáže zisk:
  1. Na stejné síti zaregistruj uzel (admin, `POST /api/v1/probe-nodes`) a spusť
     na druhém notebooku `python probe-node/node.py --server … --key … --source-key …`.
  2. Zkalibruj aspoň 2 pokoje, každý aspoň 3× (uzel běží celou dobu).
  3. Porovnej `/accuracy` a `/accuracy?probe_nodes=off`.
  4. Zisk pod ~10 procentních bodů nebo v rámci šumu = uzel nepomáhá, hardware
     nekupovat a výsledek zapsat sem. Jinak pokračovat Raspberry Pi Zero 2 W
     (stejný `node.py`) nebo ESP32.
  Po přidání uzlu je potřeba kalibraci udělat znovu (změní se sada příznaků).
- **Aplikace na vlastních zařízeních**, která hlásí vlastní parametry spojení.
  Nejsilnější signál, ale viz rozhodnutí níž.

## Rozhodnutí o RSSI (vyřešeno 2026-10-27)

Kontrakt dál vylučuje RSSI **cizích** zařízení a odposlech provozu. Vlastní
Wi-Fi karta tohoto počítače se číst smí: síť s `scope = own_device` měří jen
`wifi_scan_v1` (BSSID a dBm okolních AP z `netsh wlan`), nikdy nepinguje ani
neprochází ARP.

Zjištění z eduroamu: ARP vidí jen bránu a pár hostů (izolace klientů, síť /16),
metoda pingu tam nemá co měřit a cizí zařízení sondovat nesmíme. Zbývá lokalizovat
jen vlastní notebook. Přesnost na škole zatím neověřena (kalibrovat 2–3 pokoje ×3,
číst `/api/v1/accuracy`); když vyjde blízko náhody, napsat sem.
