param(
    [Parameter(Mandatory=$true)]
    [ValidateSet("None", "Custom_3D_LoopStrong", "Custom_3D_HybridV2")]
    [string]$Mod
)

$target = "C:\Games\Warcraft III"
$localModsRoot = "D:\WC3_Work\HD_Mods"
$manifestPath = Join-Path $localModsRoot ".active_3d_mod_manifest.txt"

if (-not (Test-Path $target)) {
    Write-Host "Game folder not found: $target" -ForegroundColor Red
    exit 1
}

# Remove only the .mdx files previously installed by this script (never touch .blp / FR patch / game files)
if (Test-Path $manifestPath) {
    Write-Host "Removing previously installed 3D mod models from $target ..." -ForegroundColor Yellow
    $prevFiles = Get-Content -Path $manifestPath -ErrorAction SilentlyContinue
    $removed = 0
    foreach ($rel in $prevFiles) {
        if ([string]::IsNullOrWhiteSpace($rel)) { continue }
        if ($rel -notlike "*.mdx") { continue }
        $full = Join-Path $target $rel
        if (Test-Path $full) {
            Remove-Item -Path $full -Force -ErrorAction SilentlyContinue
            $removed++
        }
    }
    Remove-Item -Path $manifestPath -Force -ErrorAction SilentlyContinue
    Write-Host "Removed $removed previous .mdx files." -ForegroundColor DarkGray
}

if ($Mod -eq "None") {
    Write-Host "Active 3D mode: Original Classic MDX (no 3D mod)" -ForegroundColor Green
    exit 0
}

$source = Join-Path $localModsRoot $Mod
if (-not (Test-Path $source)) {
    Write-Host "Folder $source is missing." -ForegroundColor Red
    exit 1
}

Write-Host "Applying $Mod (.mdx only) from $source -> $target ..." -ForegroundColor Cyan
$sourceRoot = (Resolve-Path $source).Path.TrimEnd('\')
$mdxFiles = Get-ChildItem -Path $sourceRoot -Recurse -File -Filter "*.mdx"
$installed = New-Object System.Collections.Generic.List[string]

foreach ($file in $mdxFiles) {
    $relPath = $file.FullName.Substring($sourceRoot.Length + 1)
    $destPath = Join-Path $target $relPath
    $destDir = Split-Path -Path $destPath -Parent
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
    }
    Copy-Item -Path $file.FullName -Destination $destPath -Force
    $installed.Add($relPath)
}

$installed | Set-Content -Path $manifestPath -Encoding UTF8
Write-Host "Done! Active 3D mod: $Mod ($($installed.Count) .mdx files installed at game root)" -ForegroundColor Green
