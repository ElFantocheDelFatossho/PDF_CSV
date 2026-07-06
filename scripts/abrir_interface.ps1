$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Resolve-Path (Join-Path $ScriptDir "..")
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Host "Ambiente .venv nao encontrado. Instalando dependencias basicas..."
    Set-Location $Root
    python -m venv .venv
    & $Python -m pip install -U pip
    & $Python -m pip install -e ".[cloud,gemini]"
}

Set-Location $Root
& $Python -m provas_ai.gui

