# Radar

Lokální aplikace pro přehled zařízení připojených k TP-Link Archer BE550 v2, historii měření a hrubý odhad místnosti po kalibraci.

Router neposkytuje RSSI. Radar proto používá pásmo a viditelné Tx/Rx linkové rychlosti (`link_fingerprint_v1`). Výsledkem je pravděpodobná zóna s mírou jistoty, ne vzdálenost ani přesný bod v půdorysu.

## Spuštění

Dvakrát klikněte na `Radar.exe`. Spouštěč připraví databázi, zapne backend a frontend a otevře:

- aplikaci: http://127.0.0.1:5173
- API dokumentaci: http://127.0.0.1:8000/docs

Při úplně prvním otevření se zobrazí formulář **Vytvoření prvního admina**. Zadejte své jméno, uživatelské jméno a vlastní heslo. Žádné přednastavené admin heslo neexistuje.

Služby ukončíte přes `Zastavit Radar.cmd`. Opakované spuštění Radaru zachová správné údaje o běžících procesech, takže zastavení funguje i po druhém dvojkliku.

## Jak přidat zařízení

Zařízení se nepřidávají ručně. Radar je načte z viditelné tabulky klientů routeru:

1. V Chromu otevřete `chrome://extensions`.
2. Zapněte **Režim pro vývojáře** a zvolte **Načíst rozbalené**.
3. Vyberte `C:\Users\tomas\OneDrive\Desktop\Projekty\Osobni\radar\collector-extension`.
4. Otevřete `http://192.168.1.1/webpages/index.html#/` a přejděte na **Klienti**.
5. V doplňku Radar načtěte viditelná zařízení, zkontrolujte je a odešlete snapshot.
6. Každá viditelná MAC adresa se automaticky založí nebo aktualizuje. V aplikaci ji uvidíte v **Zařízení** a **Historie**.

Doplněk čte pouze právě viditelný obsah tabulky po vašem kliknutí. Nepotřebuje přihlašovací údaje do Radaru a nemění nastavení routeru.

## Záložka Dosah

Ukazuje okruh každého zařízení zvlášť — prstenec s hodnotou blízkosti, z čeho je
spočítaná, odhadnutou zónu a čas posledního měření. Zařízení bez dost dlouhé
historie tam poctivě svítí pomlčka místo nuly.

## Jak vytvořit místnosti

1. Přihlaste se jako admin a otevřete **Zóny**.
2. Zadejte název místnosti.
3. Vyberte rychlé rozložení nebo upravte polohu a velikost v procentech půdorysu.
4. Zkontrolujte živý náhled a klikněte **Vytvořit zónu**.
5. Pro odhad jsou potřeba alespoň dvě zóny.

Aktuální verze používá přehledné obdélníkové schéma. Nahrání vlastního obrázku půdorysu je připravené jako další krok, není ale nutné pro zónový odhad.

## Aktivní měření (ping)

Radar si sám pinguje známá zařízení — spouští se s backendem, nic nenastavuješ.
Dělá to ze dvou důvodů:

1. **Tx/Rx rychlost se aktualizuje jen při provozu.** Nečinné zařízení hlásí starou
   hodnotu; ping ji udrží živou.
2. **Odezva, rozptyl a ztrátovost jsou samostatný signál.** Slabá cesta retransmituje,
   což se projeví na latenci dřív než na vyjednané rychlosti — a reaguje na zdi,
   ne jen na vzdálenost.

Chování se řídí proměnnými `WIFI_PROBE_*` (`probe_enabled`, `probe_interval_seconds`,
`probe_count`, `probe_payload_bytes`, `probe_timeout_ms`, `probe_concurrency`).
Velký paket (výchozí 1400 B) je záměr: doba přenosu roste s podílem payloadu a
rychlosti linky, takže rozdíl mezi rychlou a pomalou linkou překoná hrubé 1ms
rozlišení Windows pingu. Vypnout jde přes `WIFI_PROBE_ENABLED=false`.

## Automatické objevení zařízení

Radar nečeká na doplněk. Při každém měřicím cyklu si přečte **ARP tabulku tvého
počítače** (`arp -a`) — běžný systémový příkaz nad vlastním zařízením, žádný router
ani odposlech provozu — a zařízení, která ještě nezná, rovnou pinguje.

Dvě věci k tomu patří:

- Takto nalezené zařízení nemá pásmo ani Tx/Rx rychlosti, takže jeho blízkost stojí
  **jen na odezvě** (`proximity_basis: "rtt"`). Pro zónový odhad je pořád lepší
  doplnit snapshot z routeru.
- Moderní telefony mění MAC adresu. Po rotaci se takové zařízení objeví jako nové —
  není to chyba, jen důsledek soukromí na straně telefonu.

Vypnout jde přes `WIFI_PROBE_DISCOVERY_ENABLED=false`.

## Relativní blízkost

Kromě zóny hlásí Radar **blízkost 0–100**. Není to vzdálenost v metrech a záměrně
tak není prezentovaná — s jedním přístupovým bodem metry spočítat nelze. Číslo
říká, kde leží aktuální měření v rozsahu, jaký dané zařízení kdy vykázalo:
100 je jeho nejlepší spojení, 0 nejhorší. Když je historie krátká nebo plochá,
vrátí se `null` místo vymyšleného čísla.

Protože je referencí vlastní historie zařízení, hodnoty jsou srovnatelné v čase
pro jedno zařízení, ale ne mezi dvěma různými.

## Měření polohy

Jeden snapshot na odhad nestačí — model potřebuje sérii nejméně čtyř vzorků. V doplňku
proto použijte **Změřit polohu (4× / 15 s)**: odešle sérii za všechna viditelná zařízení,
takže se odhad objeví u každého z nich. Tlačítko **Odeslat jeden snapshot** slouží jen
k rychlé aktualizaci seznamu zařízení, ne k odhadu zóny.

Série se musí vejít do okna `localization_window_seconds` (výchozí 120 s). Okno se počítá
od posledního vzorku, takže odhad nezmizí jen proto, že se na Radar podíváte o chvíli
později; zastaralé zařízení se označí zvlášť po `stale_after_seconds`.

## Kalibrace a odhad

Pro každé zařízení kalibrujte alespoň dvě různé místnosti:

1. Položte zařízení do známé místnosti.
2. V **Zóny → Kalibrační průvodce** vyberte zařízení a místnost a spusťte kalibraci.
3. V tabulce klientů routeru rozbalte u stejného zařízení **Více**, aby byly vidět jeho Tx/Rx rychlosti.
4. V doplňku klikněte **Načíst viditelná zařízení**, vyberte přesně jeho MAC a spusťte **Nasbírat kalibraci (4× / 15 s)**.
5. V Radaru sběr zastavte.
6. Zařízení přesuňte do druhé místnosti a postup zopakujte.
7. Pro čerstvý odhad odešlete novou čtyřvzorkovou sérii tlačítkem **Změřit polohu**.

Doplněk před každým vzorkem kontroluje, že stále vidí vybranou MAC i její vlastní Tx/Rx. Po obnovení webu Radar rozpracovanou kalibraci znovu najde a dovolí ji dokončit.

Bez dvou kalibrovaných zón se zobrazí `MODEL_NOT_READY`. Při starých nebo příliš podobných datech se výsledek označí jako nejistý (`LOW_CONFIDENCE`). Zařízení bez nového snapshotu se po 120 sekundách zobrazí jako neaktivní.

## Přihlášení a žádosti o přístup

- První účet je admin. Admin může vytvářet zóny, spouštět kalibraci a rozhodovat o žádostech.
- Další uživatel na přihlašovací stránce zvolí **Požádat o přístup**, vyplní jméno a důvod a uloží si zobrazený stavový kód.
- Žádost se objeví pouze v **Admin → Žádosti o přístup**. Neposílá se žádný e-mail.
- Po schválení žadatel zkontroluje svůj stavový kód a nastaví si vlastní uživatelské jméno a heslo.
- Pozvánka je jednorázová a časově omezená. Nový účet má pouze čtecí oprávnění.

Tato verze je určená pro lokální testování na jednom PC (`127.0.0.1`). Přístup z dalších počítačů v domácí síti bude vyžadovat samostatné LAN nasazení; to nyní není zapnuté.

## Ověření

Spusťte `test-all.cmd`. Aktuálně ověřeno:

- backend: 72 testů a Alembic migrace `0003_probe_metrics`;
- Chrome doplněk: 15 testů;
- frontend: 19 testů, ESLint, TypeScript a produkční build;
- session cookie, CSRF, role admin/viewer, žádost → schválení → jednorázová pozvánka;
- obnovení rozpracované kalibrace, stáří aktivity a validace přesně vybraného zařízení;
- odhad z reálně rozložené série vzorků (okno se řídí `localization_window_seconds`, ne pevnými 30 s);
- parsování pingu na české i anglické konzoli včetně odolnosti proti souhrnnému řádku;
- rozlišení dvou zón jen podle odezvy, při shodných Tx/Rx rychlostech;
- obsah zůstává viditelný i tam, kde nemůže proběhnout animace;
- rotující část radaru se točí kolem středu, ne kolem vlastního tvaru;
- indikátor navigace nezasahuje do rozložení aktivní položky;
- parsování ARP tabulky včetně odfiltrování broadcastu a multicastu.

## Další postup

Stav projektu a plán dalších fází: [docs/ROADMAP.md](docs/ROADMAP.md).

## Struktura

```text
backend/             FastAPI, SQLite, Alembic, lokalizační engine a účty
frontend/            React, TypeScript, Vite
collector-extension/ Chrome Manifest V3 collector viditelné tabulky routeru
launcher/            zdroj lokálního Windows spouštěče
scripts/             spuštění, zastavení a build Radar.exe
```

Databáze je ve výchozím stavu `backend/wifi_localizer.db` a není verzovaná v Gitu.
