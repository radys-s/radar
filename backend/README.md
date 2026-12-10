# Wi-Fi Zone Backend

Lokální FastAPI backend pro read-only snapshoty viditelného seznamu klientů routeru. Backend neposílá žádné požadavky na router a neukládá přihlašovací údaje, cookies ani tokeny.

## Windows / PowerShell

```powershell
cd C:\Users\tomas\Documents\ChatGPT\wifi\backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
$env:WIFI_DATABASE_URL = "sqlite+aiosqlite:///./wifi_localizer.db"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Swagger UI: `http://127.0.0.1:8000/docs`

## Lokální přihlášení

Při prvním spuštění vrátí `GET /api/v1/auth/bootstrap/status` hodnotu
`bootstrap_required: true`. První administrátor si na stejném počítači nastaví
vlastní jméno a heslo přes jednorázový `POST /api/v1/auth/bootstrap`.
V aplikaci není univerzální výchozí heslo a bootstrap se po vytvoření prvního
účtu uzamkne.

Hesla jsou v SQLite uložena pouze jako scrypt hash. Přihlášení používá
`HttpOnly`, `Secure`, `SameSite=Strict` session cookie a změnové operace vyžadují
`X-CSRF-Token` vrácený z loginu nebo `GET /api/v1/auth/me`.

Příznak `Secure` je ve výchozím stavu zapnutý (`WIFI_AUTH_COOKIE_SECURE=true`),
aby session cookie necestovalo po obyčejném HTTP. Prohlížeče `Secure` cookie na
`http://127.0.0.1` a `http://localhost` přijmou, takže lokální vývoj přes HTTP
funguje bez dalšího nastavení. Teprve když backend nasadíte přes jinou adresu po
obyčejném HTTP, vypněte ho výslovně před spuštěním:

```powershell
$env:WIFI_AUTH_COOKIE_SECURE = "false"
```

Nový uživatel odešle jméno a důvod přes `POST /api/v1/access-requests` a
uschová si náhodný `status_code`. Admin požadavek lokálně schválí nebo
zamítne. Po schválení status endpoint zpřístupní jednorázovou pozvánku;
žádný e-mail ani cloudová služba se nepoužívá.

Pro CORS z unpacked Chrome extension nastavte před spuštěním přesný origin z `chrome://extensions`:

```powershell
$env:WIFI_CHROME_EXTENSION_ORIGIN = "chrome-extension://abcdefghijklmnopqrstuvwxyzabcdef"
```

Povolené frontendové originy jsou ve výchozím stavu pouze `http://127.0.0.1:5173` a `http://localhost:5173`. Server vždy spouštějte s `--host 127.0.0.1`.

## Testy

```powershell
cd C:\Users\tomas\Documents\ChatGPT\wifi\backend
.\.venv\Scripts\python.exe -m pytest
```

Databázové schéma se v produkci vytváří výhradně přes Alembic. Testy používají dočasnou SQLite databázi.

## Kalibrace

1. Vytvořte alespoň dvě zóny.
2. Spusťte session přes `POST /api/v1/calibrations/sessions` pro zařízení a zónu.
3. V seznamu klientů rozbalte u cílového zařízení **Více**, aby byly vidět Tx/Rx linkové rychlosti.
4. V zóně odešlete čtyřvzorkovou sérii z doplňku.
5. Session ukončete přes `POST /api/v1/calibrations/sessions/{session_id}/stop`. Každá dokončená session vyžaduje nejméně čtyři skutečné snapshoty s linkovou rychlostí v posledním 30sekundovém okně.

Stav sessions lze po obnovení UI načíst přes `GET /api/v1/calibrations/sessions?device_id=<UUID>`.

Do sample vstupují pouze `band`, `link_rate_mbps`, `rx_rate_mbps` a `tx_rate_mbps`. IP, MAC, jméno, connected time a provozní objem nejsou lokalizační features. Dokud není připojen lokalizační engine a dostupná minimální kalibrace, endpoint vrací `unknown` s `MODEL_NOT_READY`.
