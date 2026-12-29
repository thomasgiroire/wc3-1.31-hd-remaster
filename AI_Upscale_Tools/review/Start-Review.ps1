param(
    [int]$Port = 8787,
    [switch]$NoBrowser
)

$serverScript = Join-Path $PSScriptRoot 'server.ps1'
if ($NoBrowser) {
    & $serverScript -Port $Port
} else {
    & $serverScript -Port $Port -OpenBrowser
}
