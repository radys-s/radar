param(
    [switch] $NoBrowser
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$projectRoot = Split-Path -Parent $PSScriptRoot
$backendRoot = Join-Path $projectRoot "backend"
$frontendRoot = Join-Path $projectRoot "frontend"
$runtimeRoot = Join-Path $projectRoot ".radar-runtime"
$python = Join-Path $backendRoot ".venv\Scripts\python.exe"
$alembic = Join-Path $backendRoot ".venv\Scripts\alembic.exe"
$setup = Join-Path $projectRoot "setup.cmd"
$distIndex = Join-Path $frontendRoot "dist\index.html"
# With a built UI the API serves it on :8000; the Vite dev server is only a fallback.
$serveBuiltUi = Test-Path -LiteralPath $distIndex -PathType Leaf
$dashboardUrl = if ($serveBuiltUi) { "http://127.0.0.1:8000" } else { "http://127.0.0.1:5173" }
$healthUrl = "http://127.0.0.1:8000/api/v1/health"

function Write-Step([string] $message) {
    Write-Host ("  > " + $message) -ForegroundColor Green
}

function Test-LocalUrl([string] $url) {
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 1
        return $response.StatusCode -ge 200 -and $response.StatusCode -lt 500
    }
    catch {
        return $false
    }
}

function Wait-LocalUrl([string] $url, [int] $attempts = 40) {
    for ($attempt = 1; $attempt -le $attempts; $attempt++) {
        if (Test-LocalUrl $url) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Start-RadarProcess(
    [string] $name,
    [string] $filePath,
    [string[]] $argumentList,
    [string] $workingDirectory
) {
    $stdout = Join-Path $runtimeRoot ($name + ".log")
    $stderr = Join-Path $runtimeRoot ($name + ".error.log")
    $quotedArguments = @($argumentList | ForEach-Object {
        if ($_ -match '[\s"]') {
            '"' + $_.Replace('"', '\"') + '"'
        }
        else {
            $_
        }
    })
    $process = Start-Process `
        -FilePath $filePath `
        -ArgumentList $quotedArguments `
        -WorkingDirectory $workingDirectory `
        -WindowStyle Hidden `
        -RedirectStandardOutput $stdout `
        -RedirectStandardError $stderr `
        -PassThru

    Start-Sleep -Milliseconds 350
    if ($process.HasExited) {
        $details = if (Test-Path -LiteralPath $stderr) {
            (Get-Content -LiteralPath $stderr -Tail 20) -join [Environment]::NewLine
        } else {
            "Proces skončil bez chybového výstupu."
        }
        throw "$name se nepodařilo spustit.`n$details"
    }
    return $process
}

Set-Location -LiteralPath $projectRoot
New-Item -ItemType Directory -Path $runtimeRoot -Force | Out-Null

if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath (Join-Path $frontendRoot "node_modules"))) {
    Write-Step "První spuštění: instaluji chybějící závislosti"
    & $env:ComSpec /d /c $setup
    if ($LASTEXITCODE -ne 0) {
        throw "Automatická instalace závislostí selhala."
    }
}

$backendProcess = $null
$frontendProcess = $null

if (-not (Test-LocalUrl $healthUrl)) {
    Write-Step "Připravuji lokální databázi"
    $env:WIFI_DATABASE_URL = "sqlite+aiosqlite:///./wifi_localizer.db"
    Push-Location -LiteralPath $backendRoot
    try {
        & $alembic upgrade head
    }
    finally {
        Pop-Location
    }
    if ($LASTEXITCODE -ne 0) { throw "Databázová migrace selhala." }

    Write-Step "Spouštím lokalizační API"
    $backendProcess = Start-RadarProcess `
        -name "backend" `
        -filePath $python `
        -argumentList @("-m", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", "8000") `
        -workingDirectory $backendRoot
}

if (-not (Wait-LocalUrl $healthUrl)) {
    if ($backendProcess) { Stop-Process -Id $backendProcess.Id -Force -ErrorAction SilentlyContinue }
    throw "Backend se do časového limitu nepřipravil. Zkontrolujte .radar-runtime\backend.error.log."
}

if (-not $serveBuiltUi -and -not (Test-LocalUrl $dashboardUrl)) {
    Write-Step "Spouštím webové rozhraní"
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    $vite = Join-Path $frontendRoot "node_modules\vite\bin\vite.js"
    if (-not (Test-Path -LiteralPath $vite -PathType Leaf)) {
        throw "Vite nebyl nalezen. Spusťte setup.cmd a zkuste to znovu."
    }
    $frontendProcess = Start-RadarProcess `
        -name "frontend" `
        -filePath $node `
        -argumentList @($vite, "--host", "127.0.0.1", "--port", "5173") `
        -workingDirectory $frontendRoot
}

if (-not $serveBuiltUi -and -not (Wait-LocalUrl $dashboardUrl)) {
    if ($frontendProcess) { Stop-Process -Id $frontendProcess.Id -Force -ErrorAction SilentlyContinue }
    if ($backendProcess) { Stop-Process -Id $backendProcess.Id -Force -ErrorAction SilentlyContinue }
    throw "Webové rozhraní se do časového limitu nepřipravilo. Zkontrolujte .radar-runtime\frontend.error.log."
}

$statePath = Join-Path $runtimeRoot "processes.json"
$previousState = if (Test-Path -LiteralPath $statePath) {
    try { Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json }
    catch { $null }
} else { $null }

function Resolve-ProcessId($startedProcess, $storedId) {
    if ($startedProcess) { return $startedProcess.Id }
    if ($null -eq $storedId) { return $null }
    if (Get-Process -Id $storedId -ErrorAction SilentlyContinue) { return [int]$storedId }
    return $null
}

$processState = [ordered]@{
    started_at = (Get-Date).ToString("o")
    backend_pid = Resolve-ProcessId $backendProcess $previousState.backend_pid
    frontend_pid = Resolve-ProcessId $frontendProcess $previousState.frontend_pid
}
$processState | ConvertTo-Json | Set-Content -LiteralPath $statePath -Encoding utf8

Write-Step "Aplikace je připravená; otevírám prohlížeč"
if (-not $NoBrowser) {
    Start-Process $dashboardUrl
}
