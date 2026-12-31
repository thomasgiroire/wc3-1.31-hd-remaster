param(
    [int]$Port = 8787,
    [switch]$OpenBrowser
)

$ErrorActionPreference = 'Stop'

$ReviewRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
$PairsRoot = [System.IO.Path]::GetFullPath((Join-Path $ReviewRoot 'pairs'))
$FeedbackPath = [System.IO.Path]::GetFullPath((Join-Path $ReviewRoot 'feedback.json'))
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

# Auto-create pairs directory and feedback.json if missing
if (-not (Test-Path -LiteralPath $PairsRoot -PathType Container)) {
    New-Item -ItemType Directory -Path $PairsRoot -Force | Out-Null
}
if (-not (Test-Path -LiteralPath $FeedbackPath -PathType Leaf)) {
    [System.IO.File]::WriteAllText($FeedbackPath, "{}", $Utf8NoBom)
}

$MimeTypes = @{
    '.html' = 'text/html; charset=utf-8'
    '.htm'  = 'text/html; charset=utf-8'
    '.css'  = 'text/css; charset=utf-8'
    '.js'   = 'application/javascript; charset=utf-8'
    '.json' = 'application/json; charset=utf-8'
    '.png'  = 'image/png'
    '.jpg'  = 'image/jpeg'
    '.jpeg' = 'image/jpeg'
    '.webp' = 'image/webp'
    '.gif'  = 'image/gif'
    '.svg'  = 'image/svg+xml'
    '.ico'  = 'image/x-icon'
    '.txt'  = 'text/plain; charset=utf-8'
}

function Send-BytesResponse {
    param(
        [System.Net.HttpListenerResponse]$Response,
        [int]$StatusCode,
        [string]$ContentType,
        [byte[]]$Bytes
    )
    $Response.StatusCode = $StatusCode
    $Response.ContentType = $ContentType
    $Response.Headers['Cache-Control'] = 'no-store'
    $Response.ContentLength64 = $Bytes.Length
    $Response.OutputStream.Write($Bytes, 0, $Bytes.Length)
    $Response.OutputStream.Close()
}

function Send-JsonResponse {
    param(
        [System.Net.HttpListenerResponse]$Response,
        [int]$StatusCode,
        [string]$JsonText
    )
    $bytes = $Utf8NoBom.GetBytes($JsonText)
    Send-BytesResponse -Response $Response -StatusCode $StatusCode -ContentType 'application/json; charset=utf-8' -Bytes $bytes
}

function Get-RelativeUnixPath {
    param(
        [string]$BaseDir,
        [string]$FullPath
    )
    $baseWithSep = $BaseDir.TrimEnd('\', '/') + '\'
    $rel = $FullPath.Substring($baseWithSep.Length)
    return ($rel -replace '\\', '/')
}

function Encode-UrlPathSegments {
    param([string]$RelUnixPath)
    $parts = $RelUnixPath -split '/'
    $encoded = foreach ($p in $parts) { [System.Uri]::EscapeDataString($p) }
    return ($encoded -join '/')
}

function Get-VariantInfo {
    param([string]$RawKey)

    $k = $RawKey.Trim().ToLowerInvariant()
    switch ($k) {
        'orig'       { return @{ key = 'original';   label = 'Original';    order = 0 } }
        'original'   { return @{ key = 'original';   label = 'Original';    order = 0 } }
        'upscaled'   { return @{ key = 'upscaled';   label = 'Nano Banana'; order = 1 } }
        'nanobanana' { return @{ key = 'nanobanana'; label = 'Nano Banana'; order = 2 } }
        'classic'       { return @{ key = 'classic';       label = 'Classic';                    order = 3 } }
        'hdactuel'      { return @{ key = 'hdactuel';      label = 'HD actuel (lissé)';          order = 4 } }
        'varagrain'     { return @{ key = 'varagrain';     label = "Var A — Grain d'origine";    order = 5 } }
        'varbequilibre' { return @{ key = 'varbequilibre'; label = 'Var B — Équilibré';          order = 6 } }
        'varctexture'   { return @{ key = 'varctexture';   label = 'Var C — Texturé+';           order = 7 } }
        'm1pbrifyv4'    { return @{ key = 'm1pbrifyv4';    label = 'M1 PBRify v4 (DAT2)';        order = 8 } }
        'm1sdtexdat2'   { return @{ key = 'm1sdtexdat2';   label = 'M1 SkinDetail+TexDAT2';      order = 9 } }
        'm1sdusv2'      { return @{ key = 'm1sdusv2';      label = 'M1 SkinDetail+USv2 (DAT2)';  order = 10 } }
        'm1pbrifyspan'  { return @{ key = 'm1pbrifyspan';  label = 'M1 PBRify SPAN v4';          order = 11 } }
        'm1nomos2dat2'  { return @{ key = 'm1nomos2dat2';  label = 'M1 Nomos2 HQ DAT2';          order = 12 } }
        'm1drctl'       { return @{ key = 'm1drctl';       label = 'M1 Nomos2 DRCT-L';           order = 13 } }
        'm1hat'         { return @{ key = 'm1hat';         label = 'M1 Real-HAT-GAN';            order = 14 } }
        'm1ground'      { return @{ key = 'm1ground';      label = 'M1 4x Ground';               order = 15 } }
        'm1realmisc'    { return @{ key = 'm1realmisc';    label = 'M1 Realistic Misc';          order = 16 } }
        'm1realmisc50'  { return @{ key = 'm1realmisc50';  label = 'M1 Realistic Misc 50/50';    order = 17 } }
        'm1dreamshaper' { return @{ key = 'm1dreamshaper'; label = 'M1 DreamShaper Tile (0.25)'; order = 18 } }
        'm1dreamshaperfast' { return @{ key = 'm1dreamshaperfast'; label = 'M1 DreamShaper Fast (fp16)'; order = 19 } }
        'm1pbrnormrelief'   { return @{ key = 'm1pbrnormrelief';   label = 'Iter1 · PBRifyV4 + Relief Normal/Height IA'; order = 20 } }
        'm1bldgds8s18'      { return @{ key = 'm1bldgds8s18';      label = 'Iter1 · PBRifyV4 + DS8 Tile (0.18)'; order = 21 } }
        'm1bldgds8s24'      { return @{ key = 'm1bldgds8s24';      label = 'Iter1 · PBRifyV4 + DS8 Tile (0.24)'; order = 22 } }
        'm1bldgds8blend'    { return @{ key = 'm1bldgds8blend';    label = 'Iter1 · Blend DS8/PBRifyV4 (55/45)'; order = 23 } }
        'm1bldgsdxl'        { return @{ key = 'm1bldgsdxl';        label = 'Iter1 · PBRifyV4 + DreamShaper XL Tile'; order = 24 } }
        'm1charpbrrelief'   { return @{ key = 'm1charpbrrelief';   label = 'Iter2 · USv2Lite + Relief Normal/Height IA'; order = 25 } }
        'm1chards8s15'      { return @{ key = 'm1chards8s15';      label = 'Iter2 · CavityMed + DS8 Tile (0.15)'; order = 26 } }
        'm1charsdxl18'      { return @{ key = 'm1charsdxl18';      label = 'Iter2 · CavityMed + SDXL Turbo (0.18)'; order = 27 } }
        'm1charsdxl25'      { return @{ key = 'm1charsdxl25';      label = 'Iter2 · CavityMed + SDXL Turbo (0.25)'; order = 28 } }
        'm1charsdxlblend'   { return @{ key = 'm1charsdxlblend';   label = 'Iter2 · Blend SDXL/CavityMed (50/50)'; order = 29 } }
        'm1charsdxlcav'     { return @{ key = 'm1charsdxlcav';     label = 'Iter2 · SDXL (0.18) + Cavity Soft'; order = 30 } }
        default {
            $pretty = ($k -replace '[-_]+', ' ').Trim()
            if ([string]::IsNullOrWhiteSpace($pretty)) {
                $pretty = $RawKey
            } else {
                $pretty = [System.Globalization.CultureInfo]::InvariantCulture.TextInfo.ToTitleCase($pretty)
            }
            return @{ key = $k; label = $pretty; order = 10 }
        }
    }
}

function Build-AssetRecord {
    param(
        [string]$Id,
        [System.Collections.Generic.List[object]]$RawVariants
    )

    $byKey = [ordered]@{}
    foreach ($rv in $RawVariants) {
        $info = Get-VariantInfo -RawKey $rv.rawVariant
        $key = $info.key
        if (-not $byKey.Contains($key)) {
            $byKey[$key] = [ordered]@{
                key   = $key
                label = $info.label
                order = $info.order
                url   = $rv.url
            }
        }
    }

    # Disambiguate if two different keys share the same label (e.g. upscaled + nanobanana)
    $labelCounts = @{}
    foreach ($v in $byKey.Values) {
        if ($labelCounts.ContainsKey($v.label)) {
            $labelCounts[$v.label] = $labelCounts[$v.label] + 1
        } else {
            $labelCounts[$v.label] = 1
        }
    }
    foreach ($v in $byKey.Values) {
        if ($labelCounts[$v.label] -gt 1) {
            $v.label = "$($v.label) ($($v.key))"
        }
    }

    $sorted = @($byKey.Values | Sort-Object { $_.order }, { $_.label }, { $_.key })
    $variantsList = New-Object System.Collections.Generic.List[object]
    $originalUrl = $null
    foreach ($v in $sorted) {
        if ($v.key -eq 'original' -and $null -eq $originalUrl) {
            $originalUrl = $v.url
        }
        $variantsList.Add([ordered]@{
            key   = $v.key
            label = $v.label
            url   = $v.url
        })
    }

    return [ordered]@{
        id       = $Id
        name     = $Id
        original = $originalUrl
        variants = [object[]]$variantsList.ToArray()
    }
}

function Get-DiscoveredPairs {
    if (-not (Test-Path -LiteralPath $PairsRoot -PathType Container)) {
        return @()
    }

    $results = New-Object System.Collections.Generic.List[object]
    $seenIds = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    $handledFiles = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)

    # 1. Backward compatibility: <name>/original.png (or orig.png) + upscaled.png + any other PNGs in that folder
    $subDirs = Get-ChildItem -LiteralPath $PairsRoot -Directory -Recurse
    foreach ($dirObj in $subDirs) {
        $dir = $dirObj.FullName
        if ([string]::IsNullOrWhiteSpace($dir)) { continue }

        $hasOrig = (Test-Path -LiteralPath (Join-Path $dir 'original.png') -PathType Leaf) -or
                   (Test-Path -LiteralPath (Join-Path $dir 'orig.png') -PathType Leaf)
        if (-not $hasOrig) { continue }

        $pngFiles = @(Get-ChildItem -LiteralPath $dir -Filter '*.png' -File)
        if ($pngFiles.Count -eq 0) { continue }

        $id = Get-RelativeUnixPath -BaseDir $PairsRoot -FullPath $dir
        if ($seenIds.Add($id)) {
            $folderLeaf = [System.IO.Path]::GetFileName($dir)
            $rawVariants = New-Object System.Collections.Generic.List[object]
            foreach ($png in $pngFiles) {
                $handledFiles.Add($png.FullName) | Out-Null
                $stem = [System.IO.Path]::GetFileNameWithoutExtension($png.Name)
                if ($stem -match ('^' + [regex]::Escape($folderLeaf) + '_(.+)$')) {
                    $rawVariant = $Matches[1]
                } else {
                    $rawVariant = $stem
                }
                $relPath = Get-RelativeUnixPath -BaseDir $PairsRoot -FullPath $png.FullName
                $rawVariants.Add([pscustomobject]@{
                    rawVariant = $rawVariant
                    url        = '/pairs/' + (Encode-UrlPathSegments $relPath)
                })
            }
            $results.Add((Build-AssetRecord -Id $id -RawVariants $rawVariants))
        }
    }

    # 2. Discover <name>_<variant>.png (in pairs\ or subfolders)
    $groups = [ordered]@{}
    $allPngs = Get-ChildItem -LiteralPath $PairsRoot -Filter '*.png' -File -Recurse
    foreach ($file in $allPngs) {
        if ($handledFiles.Contains($file.FullName)) { continue }
        $stem = [System.IO.Path]::GetFileNameWithoutExtension($file.Name)
        if ($stem -match '^(.+)_([^_]+)$') {
            $baseName = $Matches[1]
            $rawVariant = $Matches[2]
            $relDir = ''
            if ($file.DirectoryName -ne $PairsRoot) {
                $relDir = (Get-RelativeUnixPath -BaseDir $PairsRoot -FullPath $file.DirectoryName) + '/'
            }
            $id = $relDir + $baseName
            if (-not $groups.Contains($id)) {
                $groups[$id] = New-Object System.Collections.Generic.List[object]
            }
            $relPath = Get-RelativeUnixPath -BaseDir $PairsRoot -FullPath $file.FullName
            $groups[$id].Add([pscustomobject]@{
                rawVariant = $rawVariant
                url        = '/pairs/' + (Encode-UrlPathSegments $relPath)
            })
        }
    }

    foreach ($id in $groups.Keys) {
        if ($seenIds.Add($id)) {
            $results.Add((Build-AssetRecord -Id $id -RawVariants $groups[$id]))
        }
    }

    return @($results | Sort-Object { $_.id })
}

function Read-FeedbackMap {
    if (-not (Test-Path -LiteralPath $FeedbackPath -PathType Leaf)) {
        [System.IO.File]::WriteAllText($FeedbackPath, "{}", $Utf8NoBom)
        return [ordered]@{}
    }
    $raw = [System.IO.File]::ReadAllText($FeedbackPath, $Utf8NoBom).Trim()
    if ([string]::IsNullOrWhiteSpace($raw)) {
        return [ordered]@{}
    }
    $parsed = $raw | ConvertFrom-Json
    $map = [ordered]@{}
    if ($null -ne $parsed) {
        foreach ($prop in $parsed.PSObject.Properties) {
            $map[$prop.Name] = $prop.Value
        }
    }
    return $map
}

function Write-FeedbackMap {
    param([System.Collections.IDictionary]$Map)
    if ($Map.Count -eq 0) {
        $json = "{}"
    } else {
        $json = $Map | ConvertTo-Json -Depth 6
    }
    [System.IO.File]::WriteAllText($FeedbackPath, $json, $Utf8NoBom)
}

function Resolve-SafeSubPath {
    param(
        [string]$BaseDir,
        [string]$RelativeUrlPath
    )
    $clean = $RelativeUrlPath.TrimStart('/') -replace '/', '\'
    if ([string]::IsNullOrWhiteSpace($clean)) { return $null }
    $combined = Join-Path $BaseDir $clean
    $full = [System.IO.Path]::GetFullPath($combined)
    $baseFull = $BaseDir.TrimEnd('\') + '\'
    if (-not $full.StartsWith($baseFull, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $null
    }
    return $full
}

$Prefix = "http://localhost:$Port/"
$Listener = New-Object System.Net.HttpListener
$Listener.Prefixes.Add($Prefix)

try {
    $Listener.Start()
} catch {
    Write-Error "Impossible de démarrer le serveur sur $Prefix : $($_.Exception.Message)"
    exit 1
}

Write-Host "WC3 Texture Review Server démarré sur $Prefix" -ForegroundColor Green
Write-Host "Dossier des paires : $PairsRoot" -ForegroundColor Cyan
Write-Host "Fichier feedback   : $FeedbackPath" -ForegroundColor Cyan
Write-Host "Appuyez sur Ctrl+C pour arrêter le serveur." -ForegroundColor Yellow

if ($OpenBrowser) {
    Start-Process $Prefix | Out-Null
}

try {
    while ($Listener.IsListening) {
        $context = $null
        try {
            $context = $Listener.GetContext()
        } catch [System.Net.HttpListenerException] {
            break
        } catch [System.ObjectDisposedException] {
            break
        }

        $request = $context.Request
        $response = $context.Response

        try {
            $method = $request.HttpMethod.ToUpperInvariant()
            $rawPath = $request.Url.AbsolutePath
            $decodedPath = [System.Uri]::UnescapeDataString($rawPath)

            if ($method -eq 'GET' -and $decodedPath -eq '/api/pairs') {
                $pairs = @(Get-DiscoveredPairs)
                if ($pairs.Count -eq 0) {
                    $json = '[]'
                } elseif ($pairs.Count -eq 1) {
                    $json = '[' + ($pairs[0] | ConvertTo-Json -Depth 6) + ']'
                } else {
                    $json = $pairs | ConvertTo-Json -Depth 6
                }
                Send-JsonResponse -Response $response -StatusCode 200 -JsonText $json
                continue
            }

            if ($method -eq 'GET' -and $decodedPath -eq '/api/feedback') {
                if (-not (Test-Path -LiteralPath $FeedbackPath -PathType Leaf)) {
                    [System.IO.File]::WriteAllText($FeedbackPath, "{}", $Utf8NoBom)
                }
                $json = [System.IO.File]::ReadAllText($FeedbackPath, $Utf8NoBom)
                if ([string]::IsNullOrWhiteSpace($json)) { $json = '{}' }
                Send-JsonResponse -Response $response -StatusCode 200 -JsonText $json
                continue
            }

            if ($method -eq 'POST' -and $decodedPath -eq '/api/feedback') {
                $reader = New-Object System.IO.StreamReader($request.InputStream, [System.Text.Encoding]::UTF8)
                $body = $reader.ReadToEnd()
                $reader.Close()

                if ([string]::IsNullOrWhiteSpace($body)) {
                    Send-JsonResponse -Response $response -StatusCode 400 -JsonText '{"error":"Corps JSON vide."}'
                    continue
                }

                $payload = $null
                try {
                    $payload = $body | ConvertFrom-Json
                } catch {
                    Send-JsonResponse -Response $response -StatusCode 400 -JsonText '{"error":"JSON invalide."}'
                    continue
                }

                $id = [string]$payload.id
                $status = [string]$payload.status
                $comment = if ($null -ne $payload.comment) { [string]$payload.comment } else { '' }
                $selectedVariant = $null
                if ($null -ne $payload.PSObject.Properties['selectedVariant']) {
                    $sv = [string]$payload.selectedVariant
                    if (-not [string]::IsNullOrWhiteSpace($sv)) {
                        $selectedVariant = $sv.Trim()
                    }
                }
                $updatedAt = if (-not [string]::IsNullOrWhiteSpace([string]$payload.updatedAt)) {
                    [string]$payload.updatedAt
                } else {
                    [DateTime]::UtcNow.ToString('o')
                }

                if ([string]::IsNullOrWhiteSpace($id)) {
                    Send-JsonResponse -Response $response -StatusCode 400 -JsonText '{"error":"Champ id manquant."}'
                    continue
                }
                if ($status -notin @('approved', 'rejected', 'pending')) {
                    Send-JsonResponse -Response $response -StatusCode 400 -JsonText '{"error":"Statut invalide (approved, rejected ou pending attendu)."}'
                    continue
                }

                $feedbackMap = Read-FeedbackMap
                $entry = [ordered]@{
                    id        = $id
                    status    = $status
                    comment   = $comment
                    updatedAt = $updatedAt
                }
                if ($null -ne $selectedVariant) {
                    $entry['selectedVariant'] = $selectedVariant
                }
                $feedbackMap[$id] = $entry
                Write-FeedbackMap -Map $feedbackMap

                $respObj = [ordered]@{
                    ok    = $true
                    entry = $entry
                }
                Send-JsonResponse -Response $response -StatusCode 200 -JsonText ($respObj | ConvertTo-Json -Depth 6)
                continue
            }

            if ($method -eq 'GET') {
                $targetFile = $null
                if ($decodedPath -eq '/' -or $decodedPath -eq '') {
                    $targetFile = Join-Path $ReviewRoot 'index.html'
                } elseif ($decodedPath.StartsWith('/pairs/', [System.StringComparison]::OrdinalIgnoreCase)) {
                    $subRel = $decodedPath.Substring('/pairs/'.Length)
                    $targetFile = Resolve-SafeSubPath -BaseDir $PairsRoot -RelativeUrlPath $subRel
                } else {
                    $targetFile = Resolve-SafeSubPath -BaseDir $ReviewRoot -RelativeUrlPath $decodedPath
                }

                if ($null -ne $targetFile -and (Test-Path -LiteralPath $targetFile -PathType Leaf)) {
                    $ext = [System.IO.Path]::GetExtension($targetFile).ToLowerInvariant()
                    $mime = if ($MimeTypes.ContainsKey($ext)) { $MimeTypes[$ext] } else { 'application/octet-stream' }
                    $bytes = [System.IO.File]::ReadAllBytes($targetFile)
                    Send-BytesResponse -Response $response -StatusCode 200 -ContentType $mime -Bytes $bytes
                    continue
                }

                Send-JsonResponse -Response $response -StatusCode 404 -JsonText '{"error":"Ressource introuvable."}'
                continue
            }

            Send-JsonResponse -Response $response -StatusCode 405 -JsonText '{"error":"Méthode non autorisée."}'
        } catch {
            try {
                $errJson = (@{ error = $_.Exception.Message } | ConvertTo-Json -Depth 2)
                Send-JsonResponse -Response $response -StatusCode 500 -JsonText $errJson
            } catch {
                # Ignore secondary write errors if client disconnected
            }
        }
    }
} finally {
    if ($Listener.IsListening) {
        $Listener.Stop()
    }
    $Listener.Close()
}
