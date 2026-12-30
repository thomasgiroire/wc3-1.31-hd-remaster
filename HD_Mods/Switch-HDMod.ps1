param(
    [Parameter(Mandatory=$true)]
    [ValidateSet(
        "None",
        "ClassicHD_Hive",
        "PlayGround_W3TextureHD",
        "Custom_AI_Upscale",
        "Custom_AI_Upscale_Mapped",
        "Custom_AI_HybridV2",
        "Custom_AI_HybridV3_Relief"
    )]
    [string]$Mod
)

$target = "C:\Games\Warcraft III"
$localModsRoot = "D:\WC3_Work\HD_Mods"
$nasModsRoot = "\\NAS-Synology\Dev\WC3_Work\HD_Mods"
$manifestPath = Join-Path $localModsRoot ".active_hd_mod_manifest.txt"

if (-not (Test-Path $target)) {
    Write-Host "Game folder not found: $target" -ForegroundColor Red
    exit 1
}

# Remove only the .blp files previously installed by this script (never touch FR patch / game files)
if (Test-Path $manifestPath) {
    Write-Host "Removing previously installed HD mod textures from $target ..." -ForegroundColor Yellow
    $prevFiles = Get-Content -Path $manifestPath -ErrorAction SilentlyContinue
    $removed = 0
    foreach ($rel in $prevFiles) {
        if ([string]::IsNullOrWhiteSpace($rel)) { continue }
        if ($rel -notlike "*.blp") { continue }
        $full = Join-Path $target $rel
        if (Test-Path $full) {
            Remove-Item -Path $full -Force -ErrorAction SilentlyContinue
            $removed++
        }
    }
    Remove-Item -Path $manifestPath -Force -ErrorAction SilentlyContinue
    Write-Host "Removed $removed previous .blp files." -ForegroundColor DarkGray
}

if ($Mod -eq "None") {
    Write-Host "Active mode: Original Classic SD (no HD mod)" -ForegroundColor Green
    exit 0
}

$source = Join-Path $localModsRoot $Mod
if (-not (Test-Path $source) -or ((Get-ChildItem -Path $source -Directory -Force -ErrorAction SilentlyContinue).Count -eq 0)) {
    $nasSource = Join-Path $nasModsRoot $Mod
    if ((Test-Path $nasSource) -and ((Get-ChildItem -Path $nasSource -Directory -Force -ErrorAction SilentlyContinue).Count -gt 0)) {
        $source = $nasSource
    } else {
        Write-Host "Folder $source (and NAS fallback $nasSource) is empty or missing." -ForegroundColor Red
        exit 1
    }
}

Write-Host "Applying $Mod (.blp only) from $source -> $target ..." -ForegroundColor Cyan
$sourceRoot = (Resolve-Path $source).Path.TrimEnd('\')
$blpFiles = Get-ChildItem -Path $sourceRoot -Recurse -File -Filter "*.blp"
$installed = New-Object System.Collections.Generic.List[string]

foreach ($file in $blpFiles) {
    $relPath = $file.FullName.Substring($sourceRoot.Length + 1)
    # Skip ground shadow masks (JPEG-reencoded BLP1 shadows darken the entire terrain)
    if ($relPath -like "replaceabletextures\shadows\*") { continue }
    $destPath = Join-Path $target $relPath
    $destDir = Split-Path -Path $destPath -Parent
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
    }
    Copy-Item -Path $file.FullName -Destination $destPath -Force
    $installed.Add($relPath)
}

$installed | Set-Content -Path $manifestPath -Encoding UTF8
Write-Host "Done! Active HD mod: $Mod ($($installed.Count) .blp files installed at game root)" -ForegroundColor Green
