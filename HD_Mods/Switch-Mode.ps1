<#
.SYNOPSIS
    Bascule Windows entre le mode Normal/SD (historique) et HD Full.
.EXAMPLE
    .\HD_Mods\Switch-Mode.ps1 -Mode hd
    .\HD_Mods\Switch-Mode.ps1 -Mode sd
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("sd", "normal", "hd", "full")]
    [string]$Mode
)

$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($Mode -in @("sd", "normal")) {
    Write-Host "Activation du mode Normal / SD (historique)..." -ForegroundColor Cyan
    & (Join-Path $scriptDir "Switch-AllMods.ps1") -Mode Origine
} else {
    Write-Host "Activation du mode HD Full..." -ForegroundColor Cyan
    & (Join-Path $scriptDir "Switch-AllMods.ps1") -Mode HDComplet
}
