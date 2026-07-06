[CmdletBinding()]
param(
    [ValidatePattern("^[A-Za-z0-9_.-]+$")]
    [string]$Name = "main",

    [string]$Root = "",

    [switch]$UseRootOutput
)

$ErrorActionPreference = "Stop"

if (-not $Root.Trim()) {
    $Root = Join-Path $PSScriptRoot ".."
}

function Get-ProcessInfo {
    param([int]$ProcessId)
    if ($ProcessId -le 0) {
        return $null
    }
    return Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
}

function Stop-IfAlive {
    param([int]$ProcessId)
    if ($ProcessId -le 0) {
        return
    }
    if (Get-ProcessInfo -ProcessId $ProcessId) {
        Stop-Process -Id $ProcessId -Force
        Write-Host "Processo parado: $ProcessId"
    }
}

$Root = (Resolve-Path -LiteralPath $Root).Path
if ($UseRootOutput) {
    $RuntimeRoot = Join-Path $Root "saida"
    $PidPath = Join-Path $RuntimeRoot "server-$Name.pid.json"
} else {
    $RuntimeRoot = Join-Path $Root "saida\instances\$Name"
    $PidPath = Join-Path $RuntimeRoot "server.pid.json"
}

if (-not (Test-Path -LiteralPath $PidPath)) {
    Write-Host "Nao encontrei instancia '$Name' em $RuntimeRoot"
    exit 0
}

$metadata = Get-Content -LiteralPath $PidPath -Raw | ConvertFrom-Json
$wrapperPid = [int]($metadata.wrapperPid -as [int])
$nodePid = [int]($metadata.nodePid -as [int])

if ($wrapperPid -gt 0) {
    $children = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ParentProcessId -eq $wrapperPid } |
        Select-Object -ExpandProperty ProcessId
    foreach ($child in $children) {
        Stop-IfAlive -ProcessId ([int]$child)
    }
}
Stop-IfAlive -ProcessId $nodePid
Stop-IfAlive -ProcessId $wrapperPid

$metadata | Add-Member -NotePropertyName stoppedAt -NotePropertyValue (Get-Date).ToString("o") -Force
$metadata | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $PidPath -Encoding UTF8
Write-Host "Instancia '$Name' parada."
