[CmdletBinding()]
param(
    [ValidatePattern("^[A-Za-z0-9_.-]+$")]
    [string]$Name = "main",

    [ValidateRange(1024, 65535)]
    [int]$Port = 5177,

    [string]$Root = "",

    [string]$NodePath = "",

    [switch]$Build,

    [switch]$Restart,

    [switch]$Open,

    [switch]$UseRootOutput
)

$ErrorActionPreference = "Stop"

if (-not $Root.Trim()) {
    $Root = Join-Path $PSScriptRoot ".."
}

function Resolve-RequiredPath {
    param(
        [string]$Path,
        [string]$Label
    )
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "$Label nao encontrado: $Path"
    }
    return (Resolve-Path -LiteralPath $Path).Path
}

function Get-ProcessInfo {
    param([int]$ProcessId)
    if ($ProcessId -le 0) {
        return $null
    }
    return Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
}

function Test-ProcessAlive {
    param([int]$ProcessId)
    return [bool](Get-ProcessInfo -ProcessId $ProcessId)
}

function Stop-Instance {
    param([object]$Metadata)
    $ids = @()
    if ($Metadata.nodePid) { $ids += [int]$Metadata.nodePid }
    if ($Metadata.wrapperPid) {
        $wrapperPid = [int]$Metadata.wrapperPid
        $children = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
            Where-Object { $_.ParentProcessId -eq $wrapperPid } |
            Select-Object -ExpandProperty ProcessId
        $ids += $children
        $ids += $wrapperPid
    }
    foreach ($id in ($ids | Select-Object -Unique)) {
        if (Test-ProcessAlive -ProcessId $id) {
            Stop-Process -Id $id -Force
        }
    }
}

function Read-Metadata {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) {
        return $null
    }
    try {
        return Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    } catch {
        return $null
    }
}

function Write-RunCommand {
    param(
        [string]$Path,
        [string]$Node,
        [string]$ServerJs,
        [string]$ProjectRoot,
        [string]$WorkspaceRoot,
        [string]$JobsDbPath,
        [string]$OutputDir,
        [string]$InstanceName,
        [int]$InstancePort,
        [string]$Stdout,
        [string]$Stderr
    )
    $content = @"
@echo off
set "PORT=$InstancePort"
set "PROJECT_ROOT=$ProjectRoot"
set "WORKSPACE_ROOT=$WorkspaceRoot"
set "JOBS_DB_PATH=$JobsDbPath"
set "PROVAS_AI_OUTPUT_DIR=$OutputDir"
set "PROVAS_AI_INSTANCE=$InstanceName"
cd /d "$ProjectRoot"
"$Node" "$ServerJs" >> "$Stdout" 2>> "$Stderr"
"@
    Set-Content -LiteralPath $Path -Value $content -Encoding ASCII
}

$Root = Resolve-RequiredPath -Path $Root -Label "Raiz do workspace"
$ProjectRoot = Resolve-RequiredPath -Path (Join-Path $Root "project") -Label "Projeto Node"
$ServerJs = Resolve-RequiredPath -Path (Join-Path $ProjectRoot "dist\server.js") -Label "Servidor compilado"

if (-not $NodePath.Trim()) {
    $bundled = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe"
    if (Test-Path -LiteralPath $bundled) {
        $NodePath = $bundled
    } else {
        $nodeCommand = Get-Command node -ErrorAction SilentlyContinue
        if ($nodeCommand) {
            $NodePath = $nodeCommand.Source
        }
    }
}
$NodePath = Resolve-RequiredPath -Path $NodePath -Label "Node.js"

if ($UseRootOutput) {
    $RuntimeRoot = Join-Path $Root "saida"
    $OutputDir = $RuntimeRoot
    $LogDir = Join-Path $RuntimeRoot "server-$Name-logs"
    $JobsDbPath = Join-Path $RuntimeRoot "jobs.sqlite"
    $PidPath = Join-Path $RuntimeRoot "server-$Name.pid.json"
    $RunCmdPath = Join-Path $RuntimeRoot "run-server-$Name.cmd"
} else {
    $RuntimeRoot = Join-Path $Root "saida\instances\$Name"
    $OutputDir = Join-Path $RuntimeRoot "runs"
    $LogDir = Join-Path $RuntimeRoot "logs"
    $JobsDbPath = Join-Path $RuntimeRoot "jobs.sqlite"
    $PidPath = Join-Path $RuntimeRoot "server.pid.json"
    $RunCmdPath = Join-Path $RuntimeRoot "run-server.cmd"
}
$Stdout = Join-Path $LogDir "server.log"
$Stderr = Join-Path $LogDir "server.err.log"
New-Item -ItemType Directory -Force -Path $OutputDir, $LogDir | Out-Null

$metadata = Read-Metadata -Path $PidPath
if ($metadata -and ($metadata.nodePid -or $metadata.wrapperPid)) {
    $alive = (Test-ProcessAlive -ProcessId ([int]($metadata.nodePid -as [int]))) -or
        (Test-ProcessAlive -ProcessId ([int]($metadata.wrapperPid -as [int])))
    if ($alive) {
        if (-not $Restart) {
            Write-Host "Instancia '$Name' ja esta rodando em $($metadata.url). Use -Restart para reiniciar apenas ela."
            exit 0
        }
        Stop-Instance -Metadata $metadata
        Start-Sleep -Milliseconds 800
    }
}

$portOwners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
if ($portOwners) {
    $ownerText = ($portOwners | ForEach-Object {
            $proc = Get-ProcessInfo -ProcessId ([int]$_)
            if ($proc) { "$_ $($proc.CommandLine)" } else { "$_" }
        }) -join "; "
    throw "Porta $Port ja esta ocupada. Nao matei outro servidor. Dono(s): $ownerText"
}

if ($Build) {
    $tsc = Join-Path $ProjectRoot "node_modules\typescript\bin\tsc"
    $tsc = Resolve-RequiredPath -Path $tsc -Label "TypeScript compiler"
    & $NodePath $tsc
}

Write-RunCommand `
    -Path $RunCmdPath `
    -Node $NodePath `
    -ServerJs $ServerJs `
    -ProjectRoot $ProjectRoot `
    -WorkspaceRoot $Root `
    -JobsDbPath $JobsDbPath `
    -OutputDir $OutputDir `
    -InstanceName $Name `
    -InstancePort $Port `
    -Stdout $Stdout `
    -Stderr $Stderr

$wrapper = Start-Process -FilePath "cmd.exe" -ArgumentList @("/d", "/c", "`"$RunCmdPath`"") -WindowStyle Hidden -PassThru

$nodePid = 0
$deadline = (Get-Date).AddSeconds(20)
while ((Get-Date) -lt $deadline) {
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
        $nodePid = [int]$listener.OwningProcess
        break
    }
    if (-not (Test-ProcessAlive -ProcessId $wrapper.Id)) {
        $tail = if (Test-Path -LiteralPath $Stderr) { (Get-Content -LiteralPath $Stderr -Tail 20) -join "`n" } else { "" }
        throw "Instancia '$Name' encerrou antes de abrir a porta $Port.`n$tail"
    }
    Start-Sleep -Milliseconds 300
}

if (-not $nodePid) {
    Stop-Instance -Metadata ([pscustomobject]@{ wrapperPid = $wrapper.Id; nodePid = 0 })
    throw "Instancia '$Name' nao abriu a porta $Port dentro do tempo esperado."
}

$url = "http://localhost:$Port"
$state = [ordered]@{
    name = $Name
    port = $Port
    url = $url
    root = $Root
    projectRoot = $ProjectRoot
    outputDir = $OutputDir
    jobsDbPath = $JobsDbPath
    logDir = $LogDir
    useRootOutput = [bool]$UseRootOutput
    wrapperPid = $wrapper.Id
    nodePid = $nodePid
    startedAt = (Get-Date).ToString("o")
}
$state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $PidPath -Encoding UTF8

Write-Host "Instancia '$Name' ativa em $url"
Write-Host "  nodePid: $nodePid"
Write-Host "  jobs:    $JobsDbPath"
Write-Host "  saida:   $OutputDir"
Write-Host "  logs:    $LogDir"

if ($Open) {
    Start-Process $url
}
