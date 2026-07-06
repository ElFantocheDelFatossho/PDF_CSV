[CmdletBinding()]
param(
    [string]$Root = ""
)

$ErrorActionPreference = "Stop"

if (-not $Root.Trim()) {
    $Root = Join-Path $PSScriptRoot ".."
}

function Test-Alive {
    param([int]$ProcessId)
    if ($ProcessId -le 0) {
        return $false
    }
    return [bool](Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue)
}

$Root = (Resolve-Path -LiteralPath $Root).Path
$SaidaRoot = Join-Path $Root "saida"
$instanceFiles = @()
if (Test-Path -LiteralPath $SaidaRoot) {
    $instanceFiles += Get-ChildItem -LiteralPath $SaidaRoot -Filter "server-*.pid.json" -File -ErrorAction SilentlyContinue
}
$InstancesRoot = Join-Path $SaidaRoot "instances"
if (Test-Path -LiteralPath $InstancesRoot) {
    $instanceFiles += Get-ChildItem -LiteralPath $InstancesRoot -Filter "server.pid.json" -Recurse -File -ErrorAction SilentlyContinue
}

if (-not $instanceFiles) {
    Write-Host "Nenhuma instancia registrada em $SaidaRoot"
    exit 0
}

$rows = $instanceFiles |
    ForEach-Object {
        try {
            $data = Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json
            [pscustomobject]@{
                Name = $data.name
                Port = $data.port
                Alive = (Test-Alive -ProcessId ([int]($data.nodePid -as [int])))
                Url = $data.url
                NodePid = $data.nodePid
                JobsDb = $data.jobsDbPath
                OutputDir = $data.outputDir
            }
        } catch {
            [pscustomobject]@{
                Name = $_.Directory.Name
                Port = ""
                Alive = $false
                Url = ""
                NodePid = ""
                JobsDb = ""
                OutputDir = ""
            }
        }
    }

$rows | Sort-Object Name | Format-Table -AutoSize
