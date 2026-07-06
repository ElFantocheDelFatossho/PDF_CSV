param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Resolve-Path (Join-Path $ScriptDir "..")
$EnvPath = Join-Path $Root ".env"
$Python = Join-Path $Root ".venv\Scripts\python.exe"

function Read-SecretPlain {
    param(
        [Parameter(Mandatory = $true)][string]$Prompt,
        [string]$Default = ""
    )

    $suffix = ""
    if ($Default) {
        $suffix = " [Enter para manter]"
    }
    $secure = Read-Host -Prompt "$Prompt$suffix" -AsSecureString
    if ($secure.Length -eq 0) {
        return $Default
    }

    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

function Read-ExistingEnv {
    param([string]$Path)
    $data = @{}
    if (-not (Test-Path -LiteralPath $Path)) {
        return $data
    }
    foreach ($line in Get-Content -LiteralPath $Path) {
        if ($line -match "^\s*#" -or $line -notmatch "=") {
            continue
        }
        $parts = $line -split "=", 2
        $data[$parts[0].Trim()] = $parts[1]
    }
    return $data
}

if ((Test-Path -LiteralPath $EnvPath) -and -not $Force) {
    Write-Host ".env existente encontrado; valores atuais serao preservados se voce pressionar Enter."
}

$existing = Read-ExistingEnv -Path $EnvPath

$geminiKey = Read-SecretPlain -Prompt "Nova GEMINI_API_KEY" -Default $existing["GEMINI_API_KEY"]
$geminiModel = $existing["GEMINI_MODEL"]
if (-not $geminiModel) {
    $geminiModel = "gemini-3.5-flash"
}

Write-Host ""
Write-Host "Cloudinary: preencha as 3 variaveis separadas."
$cloudName = Read-SecretPlain -Prompt "CLOUDINARY_CLOUD_NAME" -Default $existing["CLOUDINARY_CLOUD_NAME"]
$cloudKey = Read-SecretPlain -Prompt "CLOUDINARY_API_KEY" -Default $existing["CLOUDINARY_API_KEY"]
$cloudSecret = Read-SecretPlain -Prompt "CLOUDINARY_API_SECRET" -Default $existing["CLOUDINARY_API_SECRET"]
$cloudFolder = $existing["CLOUDINARY_FOLDER"]
if (-not $cloudFolder) {
    $cloudFolder = "provas-ai"
}

$lines = @(
    "# Arquivo local. Nao commitar.",
    "GEMINI_API_KEY=$geminiKey",
    "GEMINI_MODEL=$geminiModel",
    "",
    "CLOUDINARY_CLOUD_NAME=$cloudName",
    "CLOUDINARY_API_KEY=$cloudKey",
    "CLOUDINARY_API_SECRET=$cloudSecret",
    "CLOUDINARY_FOLDER=$cloudFolder"
)

Set-Content -LiteralPath $EnvPath -Value $lines -Encoding UTF8
Write-Host ""
Write-Host ".env atualizado em $EnvPath"

if (Test-Path -LiteralPath $Python) {
    & $Python -m provas_ai check-secrets
}
else {
    Write-Host "Ambiente .venv nao encontrado; rode: python -m provas_ai check-secrets"
}

