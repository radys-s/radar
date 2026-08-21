$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$sourcePath = Join-Path $projectRoot "launcher\RadarLauncher.cs"
$iconPath = Join-Path $projectRoot "launcher\radar.ico"
$outputPath = Join-Path $projectRoot "Radar.exe"
$compilerCandidates = @(
    "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe"
)
$compiler = $compilerCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1

if (-not $compiler) { throw "Windows C# kompilátor nebyl nalezen." }
if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) { throw "Chybí $sourcePath" }

Add-Type -AssemblyName System.Drawing
$bitmap = New-Object System.Drawing.Bitmap 256, 256
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$graphics.Clear([System.Drawing.Color]::Transparent)
$darkBrush = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(255, 17, 22, 17))
$acidBrush = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(255, 200, 255, 98))
$ringPen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(180, 200, 255, 98)), 7
$sweepPen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(230, 200, 255, 98)), 9
$graphics.FillEllipse($darkBrush, 8, 8, 240, 240)
$graphics.DrawEllipse($ringPen, 46, 46, 164, 164)
$graphics.DrawEllipse($ringPen, 82, 82, 92, 92)
$graphics.DrawLine($sweepPen, 128, 128, 196, 64)
$graphics.FillEllipse($acidBrush, 114, 114, 28, 28)

$pngStream = New-Object System.IO.MemoryStream
$bitmap.Save($pngStream, [System.Drawing.Imaging.ImageFormat]::Png)
$pngBytes = $pngStream.ToArray()
$iconStream = [System.IO.File]::Open($iconPath, [System.IO.FileMode]::Create)
$writer = New-Object System.IO.BinaryWriter $iconStream
$writer.Write([UInt16]0)
$writer.Write([UInt16]1)
$writer.Write([UInt16]1)
$writer.Write([Byte]0)
$writer.Write([Byte]0)
$writer.Write([Byte]0)
$writer.Write([Byte]0)
$writer.Write([UInt16]1)
$writer.Write([UInt16]32)
$writer.Write([UInt32]$pngBytes.Length)
$writer.Write([UInt32]22)
$writer.Write($pngBytes)
$writer.Dispose()
$iconStream.Dispose()
$pngStream.Dispose()
$graphics.Dispose()
$bitmap.Dispose()
$darkBrush.Dispose()
$acidBrush.Dispose()
$ringPen.Dispose()
$sweepPen.Dispose()

& $compiler `
    /nologo `
    /target:winexe `
    /platform:anycpu `
    /optimize+ `
    "/win32icon:$iconPath" `
    "/out:$outputPath" `
    /reference:System.dll `
    /reference:System.Core.dll `
    /reference:System.Drawing.dll `
    /reference:System.Windows.Forms.dll `
    $sourcePath

if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $outputPath -PathType Leaf)) {
    throw "Sestavení Radar.exe selhalo."
}

$file = Get-Item -LiteralPath $outputPath
Write-Host "Vytvořeno: $($file.FullName) ($($file.Length) B)"
