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

- **Identita zařízení přes náhodné MAC** — spojení podle hostname, IP a ručně
  („tohle je stejný telefon"), ať historie přežije rotaci adresy.
- **Průběžné učení** — tlačítko „ano, jsem tady" u živého odhadu přidá
  označený vzorek bez formální kalibrace.
- **Mesh / víc AP** — když router ukazuje, ke kterému AP je klient připojený,
  je to samo o sobě informace o místnosti.
- **Adaptéry routerů** — `parsers/<router>.js` + registr. Další router = nový
  soubor, ne přepis.

## Fáze 3 — prolomit limit jednoho bodu (~200–500 Kč)

- **Druhý měřicí uzel** — ESP32 (~150 Kč), starý telefon nebo Raspberry Pi,
  který pinguje stejná zařízení a posílá odezvu na backend. Odezva ze dvou
  a více míst dává skutečně 2D otisk — největší dostupný skok v přesnosti.
  Potřebuje `probe_node_id` u měření a příznaky po uzlech.
- **Aplikace na vlastních zařízeních**, která hlásí vlastní parametry spojení.
  Nejsilnější signál, ale viz rozhodnutí níž.

## Otevřené rozhodnutí

Kontrakt projektu vylučuje RSSI. Zařízení, které čte **vlastní** sílu signálu,
je lokální a legitimní a přesnost by výrazně zvedlo. Ponechat, nebo pravidlo
uvolnit, je rozhodnutí vlastníka projektu. Odposlech provozu cizích zařízení
zůstává mimo v každém případě.
