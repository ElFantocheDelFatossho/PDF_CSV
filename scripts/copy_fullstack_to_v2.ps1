[CmdletBinding()]
param(
    [string]$SourceRoot = "",
    [string]$TargetRoot = "D:\PDF CSV v2",
    [switch]$IncludeRuntime
)

$ErrorActionPreference = "Stop"

if (-not $SourceRoot.Trim()) {
    $SourceRoot = Join-Path $PSScriptRoot ".."
}

$SourceRoot = (Resolve-Path -LiteralPath $SourceRoot).Path
$targetParent = Split-Path -Parent $TargetRoot
if (-not (Test-Path -LiteralPath $targetParent)) {
    throw "Pasta pai do destino nao existe: $targetParent"
}

$sourceFull = [System.IO.Path]::GetFullPath($SourceRoot).TrimEnd("\")
$targetFull = [System.IO.Path]::GetFullPath($TargetRoot).TrimEnd("\")
if ($sourceFull -eq $targetFull) {
    throw "Origem e destino sao iguais."
}
if ($targetFull.StartsWith($sourceFull + "\", [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Destino fica dentro da origem. Isso criaria copia recursiva infinita: $targetFull"
}

New-Item -ItemType Directory -Force -Path $targetFull | Out-Null

$logDir = Join-Path $SourceRoot "saida\copy-logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir ("copy-fullstack-v2-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")

$args = @(
    $sourceFull,
    $targetFull,
    "/E",
    "/COPY:DAT",
    "/DCOPY:DAT",
    "/R:1",
    "/W:1",
    "/XJ",
    "/FFT",
    "/NP",
    "/TEE",
    "/LOG:$logPath"
)

if (-not $IncludeRuntime) {
    $args += @("/XD", "saida")
}

Write-Host "Copiando fullstack:"
Write-Host "  origem:  $sourceFull"
Write-Host "  destino: $targetFull"
Write-Host "  envs:    incluidos (.env e project\\.env)"
if ($IncludeRuntime) {
    Write-Host "  saida:   incluida"
} else {
    Write-Host "  saida:   separada/nao copiada; o destino usa a propria saida"
}
Write-Host "  log:     $logPath"

& robocopy @args
$exitCode = $LASTEXITCODE
if ($exitCode -ge 8) {
    throw "Robocopy falhou com codigo $exitCode. Veja $logPath"
}

New-Item -ItemType Directory -Force -Path (Join-Path $targetFull "saida") | Out-Null
Write-Host "Copia fullstack concluida com codigo robocopy $exitCode."
