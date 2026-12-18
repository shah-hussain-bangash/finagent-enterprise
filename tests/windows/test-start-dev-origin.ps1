$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot '../../scripts/windows/start-dev.ps1'
$source = Get-Content -Raw -LiteralPath $scriptPath
$start = $source.IndexOf('$envSettings = @{}')
$end = $source.IndexOf('$py = Join-Path', $start)
if ($start -lt 0 -or $end -le $start) { throw 'Startup configuration section not found.' }

# Run only configuration handling with synthetic settings: no Docker, migrations or services.
$testBody = @'
param([int]$WebPort = 3001)
$ApiPort = 8001
function Get-Content {
    param([string]$Path)
    if ($Path -ne '.env') { throw 'Unexpected settings file.' }
    return @('FINAGENT_WEB_HOST_PORT=3001', 'FINAGENT_WEB_ORIGIN=http://127.0.0.1:3001')
}
'@ + "`n" + $source.Substring($start, $end - $start) + @'

[pscustomobject]@{ Port = $WebPort; Origin = $env:FINAGENT_WEB_ORIGIN }
'@
$configuration = [scriptblock]::Create($testBody)
$oldOrigin = [Environment]::GetEnvironmentVariable('FINAGENT_WEB_ORIGIN', 'Process')
$oldPort = [Environment]::GetEnvironmentVariable('FINAGENT_WEB_HOST_PORT', 'Process')
try {
    $blocked = $false
    try { & $configuration -WebPort 3002 | Out-Null }
    catch { $blocked = $_.Exception.Message -like 'WebPort does not match*' }
    if (-not $blocked) { throw 'A conflicting origin must be rejected before services start.' }
    $matching = & $configuration -WebPort 3001
    if ($matching.Port -ne 3001 -or $matching.Origin -ne 'http://127.0.0.1:3001') {
        throw 'A matching explicit port must be accepted.'
    }
    $default = & $configuration
    if ($default.Port -ne 3001 -or $default.Origin -ne 'http://127.0.0.1:3001') {
        throw 'The configured default port must be preserved.'
    }
    Write-Output 'Local web origin and port checks passed.'
} finally {
    [Environment]::SetEnvironmentVariable('FINAGENT_WEB_ORIGIN', $oldOrigin, 'Process')
    [Environment]::SetEnvironmentVariable('FINAGENT_WEB_HOST_PORT', $oldPort, 'Process')
}
