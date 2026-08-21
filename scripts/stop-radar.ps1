$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$statePath = Join-Path $projectRoot ".radar-runtime\processes.json"

$state = if (Test-Path -LiteralPath $statePath) {
    try { Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json }
    catch { [pscustomobject]@{ backend_pid = $null; frontend_pid = $null } }
} else {
    [pscustomobject]@{ backend_pid = $null; frontend_pid = $null }
}
$stopped = 0
$candidateIds = @()

function Test-RadarProcess($candidate) {
    if (-not $candidate) { return $false }
    $expectedBackend = Join-Path $projectRoot "backend\.venv\Scripts\python.exe"
    if ($candidate.Path -ieq $expectedBackend) { return $true }

    if ($candidate.ProcessName -ine "node") { return $false }
    $commandLine = (Get-CimInstance Win32_Process -Filter "ProcessId = $($candidate.Id)" -ErrorAction SilentlyContinue).CommandLine
    return $commandLine -like "*$projectRoot*frontend*node_modules*vite*"
}

foreach ($storedId in @($state.backend_pid, $state.frontend_pid)) {
    if ($null -eq $storedId) { continue }
    $storedProcess = Get-Process -Id $storedId -ErrorAction SilentlyContinue
    if (Test-RadarProcess $storedProcess) { $candidateIds += $storedProcess.Id }
}

foreach ($port in @(8000, 5173)) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $listener) { continue }

    $candidate = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
    if (-not $candidate) { continue }

    if (Test-RadarProcess $candidate) { $candidateIds += $candidate.Id }
}

foreach ($processId in @($candidateIds | Select-Object -Unique)) {
    $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
    if ($process) {
        Stop-Process -Id $processId -Force
        $stopped++
    }
}

Write-Host "Radar zastaven. Ukončených procesů: $stopped"
