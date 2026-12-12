<#
.SYNOPSIS
  Read-only diagnostics for the local FinAgent stack. Prints NO secrets (only whether keys are set).
#>
param([int]$ApiPort = 8001, [int]$WebPort = 3001, [int]$MockBankPort = 8100)
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root
function Check($name, $ok, $detail) { "{0,-34} {1,-5} {2}" -f $name, ($(if ($ok) { "OK" } else { "FAIL" })), $detail }

Check "python 3.12" ((python --version 2>&1) -match "3\.12") (python --version 2>&1)
Check "node >= 22" ((node --version) -match "^v2[2-9]") (node --version)
Check "docker" ([bool](Get-Command docker -ErrorAction SilentlyContinue)) ""
Check ".venv" (Test-Path ".venv\Scripts\python.exe") ""
if (Test-Path ".venv\Scripts\python.exe") {
    $venvVersion = & .venv\Scripts\python.exe --version 2>&1
    Check "project Python executable" ($LASTEXITCODE -eq 0) $(if ($LASTEXITCODE -eq 0) { "$venvVersion" } else { "The project environment could not start; repair it before setup." })
}
Check ".env present" (Test-Path ".env") ""
if (Test-Path ".env") {
    $settings = @{}
    Get-Content .env | Where-Object { $_ -match '^[A-Z_]+=' } | ForEach-Object {
        $key, $value = $_ -split '=', 2
        $settings[$key] = $value
    }
    if (-not $PSBoundParameters.ContainsKey('ApiPort') -and $settings.FINAGENT_API_HOST_PORT) { $ApiPort = [int]$settings.FINAGENT_API_HOST_PORT }
    if (-not $PSBoundParameters.ContainsKey('WebPort') -and $settings.FINAGENT_WEB_HOST_PORT) { $WebPort = [int]$settings.FINAGENT_WEB_HOST_PORT }
    if (-not $PSBoundParameters.ContainsKey('MockBankPort') -and $settings.FINAGENT_MOCKBANK_HOST_PORT) { $MockBankPort = [int]$settings.FINAGENT_MOCKBANK_HOST_PORT }
    $keys = Get-Content .env | Where-Object { $_ -match "^[A-Z_]+=" } | ForEach-Object { ($_ -split "=", 2)[0] }
    foreach ($k in "FINAGENT_DATABASE_URL", "FINAGENT_DEV_JWT_SECRET", "FINAGENT_APP_DB_PASSWORD", "FINAGENT_WEB_SESSION_SECRET") {
        Check "  $k set" ($keys -contains $k) "(value not shown)"
    }
}
$ps = docker compose ps --format "{{.Service}}={{.State}}" 2>$null
foreach ($svc in "postgres", "redis", "mock-bank") { Check "container $svc" ($ps -match "$svc=running") "" }
try { $r = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$ApiPort/health/ready" -TimeoutSec 3; Check "api ready" ($r.StatusCode -eq 200) "" }
catch { Check "api ready" $false "not reachable on $ApiPort" }
try {
    $passwordConfig = Invoke-RestMethod "http://127.0.0.1:$ApiPort/api/v1/auth/password/config" -TimeoutSec 3
    Check "password sign-in" ($passwordConfig.enabled -eq $true) $(if ($passwordConfig.enabled -eq $true) { "enabled" } else { "disabled or unavailable; check local auth configuration" })
} catch { Check "password sign-in" $false "API configuration not reachable on $ApiPort" }
try { $r = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$WebPort/signin" -TimeoutSec 5; Check "web" ($r.StatusCode -eq 200) "" }
catch { Check "web" $false "not reachable on $WebPort" }
try { $r = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$MockBankPort/docs" -TimeoutSec 3; Check "mock bank" ($r.StatusCode -eq 200) "" }
catch { Check "mock bank" $false "not reachable on $MockBankPort" }
& .venv\Scripts\python.exe -m alembic current 2>$null | ForEach-Object { Check "alembic revision" ($_ -match "head") $_ }
