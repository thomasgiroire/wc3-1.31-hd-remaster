param(
    [Parameter(Mandatory=$true)]
    [ValidateSet("Origine", "HDComplet")]
    [string]$Mode,

    [switch]$NoReShade
)

$scriptDir = $PSScriptRoot
$hdScript = Join-Path $scriptDir "Switch-HDMod.ps1"
$m3dScript = Join-Path $scriptDir "Switch-3DMod.ps1"
$fxScript = Join-Path $scriptDir "Switch-FXMod.ps1"
$rsScript = Join-Path $scriptDir "Switch-ReShade.ps1"

if ($Mode -eq "Origine") {
    Write-Host "=== Bascule vers : ORIGINE (Warcraft III 1.31.1 classique) ===" -ForegroundColor Yellow
    & $hdScript -Mod None
    & $m3dScript -Mod None
    & $fxScript -Mod None
    & $rsScript -Action Disable
    Write-Host "=== Termine : mode ORIGINE actif (patch FR conserve) ===" -ForegroundColor Green
} else {
    Write-Host "=== Bascule vers : HD COMPLET (Textures V3 + 3D Hybride V2 + Particules FX) ===" -ForegroundColor Cyan
    & $hdScript -Mod Custom_AI_HybridV3_Relief
    & $m3dScript -Mod Custom_3D_HybridV2
    & $fxScript -Mod Custom_FX_Particles
    if ($NoReShade) {
        & $rsScript -Action Disable
        Write-Host "ReShade desactive (-NoReShade)." -ForegroundColor DarkGray
    } else {
        & $rsScript -Action Enable
    }
    Write-Host "=== Termine : mode HD COMPLET actif ===" -ForegroundColor Green
}
