param(
    [Parameter(Mandatory=$true)]
    [ValidateSet("Enable", "Disable")]
    [string]$Action
)

$gameBin = "C:\Games\Warcraft III\x86_64"
$srcDir = "D:\WC3_Work\HD_Mods\ReShade_WC3"

if (-not (Test-Path $gameBin)) {
    Write-Host "Game x86_64 folder not found: $gameBin" -ForegroundColor Red
    exit 1
}

$itemsToRemove = @("dxgi.dll", "ReShade.ini", "WC3_ClassicHD.ini", "ReShade.log", "ReShadePreset.ini")
if ($Action -eq "Disable") {
    Write-Host "Removing ReShade from $gameBin ..." -ForegroundColor Yellow
    foreach ($name in $itemsToRemove) {
        $p = Join-Path $gameBin $name
        if (Test-Path $p) {
            Remove-Item -Path $p -Force -ErrorAction SilentlyContinue
            Write-Host "  Removed $name" -ForegroundColor DarkGray
        }
    }
    $shDir = Join-Path $gameBin "reshade-shaders"
    if (Test-Path $shDir) {
        Remove-Item -Path $shDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "  Removed reshade-shaders\" -ForegroundColor DarkGray
    }
    Write-Host "ReShade disabled cleanly." -ForegroundColor Green
    exit 0
}

if (-not (Test-Path (Join-Path $srcDir "ReShade64.dll"))) {
    Write-Host "Missing ReShade64.dll in $srcDir" -ForegroundColor Red
    exit 1
}

Write-Host "Installing ReShade (Direct3D 11) + WC3_ClassicHD preset -> $gameBin ..." -ForegroundColor Cyan
Copy-Item (Join-Path $srcDir "ReShade64.dll") (Join-Path $gameBin "dxgi.dll") -Force
Copy-Item (Join-Path $srcDir "ReShade.ini") (Join-Path $gameBin "ReShade.ini") -Force
Copy-Item (Join-Path $srcDir "WC3_ClassicHD.ini") (Join-Path $gameBin "WC3_ClassicHD.ini") -Force

$dstShaders = Join-Path $gameBin "reshade-shaders"
if (Test-Path $dstShaders) {
    Remove-Item -Path $dstShaders -Recurse -Force -ErrorAction SilentlyContinue
}
Copy-Item (Join-Path $srcDir "reshade-shaders") $dstShaders -Recurse -Force

Write-Host "Done! ReShade enabled. In game: [Home] opens menu, [Insert] toggles effects." -ForegroundColor Green
