<#
.SYNOPSIS
  Process one synthetic local document with the optional OCR adapter.
.DESCRIPTION
  Uses settings from the selected local environment directory. OCR and PATH changes
  apply only while this script runs. The document worker rejects non-local environments.
  Only eligible pending versions of the specified document are processed; a document
  already marked OCR_UNAVAILABLE needs a new version before it can be processed again.
#>
param(
    [Parameter(Mandatory = $true)][guid]$DocumentId,
    [Parameter(Mandatory = $true)][string]$SettingsDirectory,
    [string]$PythonPath,
    [string]$TesseractPath,
    [string]$PdfRendererPath,
    [string]$RedisUrl
)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$settings = (Resolve-Path -LiteralPath $SettingsDirectory).Path
if (-not (Test-Path -LiteralPath (Join-Path $settings '.env') -PathType Leaf)) {
    throw 'The selected settings directory does not contain a .env file.'
}
if (-not $PythonPath) { $PythonPath = Join-Path $settings '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw 'Python was not found.' }
if (-not $TesseractPath) {
    $command = Get-Command tesseract -ErrorAction SilentlyContinue
    if ($command) { $TesseractPath = $command.Source }
    elseif (Test-Path -LiteralPath 'C:\Program Files\Tesseract-OCR\tesseract.exe') {
        $TesseractPath = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
    }
}
if (-not $PdfRendererPath) {
    $command = Get-Command pdftoppm -ErrorAction SilentlyContinue
    if ($command) { $PdfRendererPath = $command.Source }
}
foreach ($tool in @($TesseractPath, $PdfRendererPath)) {
    if (-not $tool -or -not (Test-Path -LiteralPath $tool -PathType Leaf)) {
        throw 'Tesseract or pdftoppm was not found. Supply their executable paths to this script.'
    }
}

$saved = @{}
foreach ($name in @('PATH', 'PYTHONPATH', 'FINAGENT_OCR_BACKEND', 'FINAGENT_REDIS_URL')) {
    $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}
$originalLocation = Get-Location
try {
    $env:PATH = "$(Split-Path -Parent $TesseractPath);$(Split-Path -Parent $PdfRendererPath);$($saved['PATH'])"
    $env:PYTHONPATH = "$(Join-Path $project 'src');$($saved['PYTHONPATH'])"
    $env:FINAGENT_OCR_BACKEND = 'tesseract'
    if ($RedisUrl) { $env:FINAGENT_REDIS_URL = $RedisUrl }
    Set-Location -LiteralPath $settings
    & $PythonPath -m finagent.documents.worker --once --document-id $DocumentId.ToString()
    if ($LASTEXITCODE -ne 0) { throw "Document processing failed (exit code $LASTEXITCODE)." }
} finally {
    Set-Location -LiteralPath $originalLocation.Path
    foreach ($name in $saved.Keys) {
        [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process')
    }
}
