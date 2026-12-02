[CmdletBinding()]
param([Parameter(Mandatory)][ValidateSet('Start','Status','Stop')][string]$Action, [int]$ApiPort, [int]$FrontendPort)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).ProviderPath
if ($ApiPort -eq $FrontendPort) { throw 'Choose distinct API and frontend ports.' }
$local = Join-Path $project '.local'
$runtime = Join-Path $local "dev-services-$ApiPort-$FrontendPort"
$null = New-Item -ItemType Directory -Path $runtime -Force
$statePath = Join-Path $runtime 'processes.json'
$apiUrl = "http://127.0.0.1:$ApiPort"
$frontendUrl = "http://127.0.0.1:$FrontendPort"
$python = Join-Path $project '.venv\Scripts\python.exe'
$backend = Join-Path $project 'backend'
$frontend = Join-Path $project 'frontend'
$pgRoot = Join-Path $local 'postgres17'
$pgData = Join-Path $pgRoot 'phase2-data'
$pgCtl = Join-Path $pgRoot 'bin\pg_ctl.exe'
$pgServer = Join-Path $pgRoot 'bin\postgres.exe'
$pgPid = Join-Path $pgData 'postmaster.pid'
$order = @('worker', 'frontend', 'api', 'postgres')
$runtimeLock = [IO.File]::Open((Join-Path $local 'dev-services.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
$state = @{}

function Save-NexusState {
    $temporary = $statePath + '.tmp'
    [IO.File]::WriteAllText($temporary, (ConvertTo-Json -InputObject $state -Depth 4))
    Move-Item -LiteralPath $temporary -Destination $statePath -Force
}

function Get-NexusOwnedProcess([string]$Name) {
    if (!$state.ContainsKey($Name)) { return }
    $record = $state[$Name]
    $process = Get-Process -Id $record.pid -ErrorAction SilentlyContinue
    if ($process -and $process.Path -and $process.Path -ieq $record.path -and
        $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $record.started) {
        return $process
    }
}

function Record-NexusProcess([string]$Name, [System.Diagnostics.Process]$Process, [string]$ExpectedPath) {
    $confirmed = $null
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        $candidate = Get-Process -Id $Process.Id -ErrorAction SilentlyContinue
        if ($candidate -and $candidate.Path -ieq $ExpectedPath) { $confirmed = $candidate; break }
        if ($Process.HasExited) { break }
        Start-Sleep -Milliseconds 100
    }
    if (!$confirmed) { throw "Could not confirm executable for $Name. Check $runtime\$Name.err.log." }
    $state[$Name] = @{
        pid = $confirmed.Id
        path = $confirmed.Path
        started = $confirmed.StartTime.ToUniversalTime().Ticks.ToString()
    }
    Save-NexusState
}

function Stop-NexusProcess([string]$Name) {
    $process = Get-NexusOwnedProcess $Name
    if ($process) {
        if ($Name -eq 'postgres') {
            $runningPid = Get-Content -LiteralPath $pgPid -TotalCount 1 -ErrorAction SilentlyContinue
            if ($process.Path -ine $pgServer -or $runningPid -ne $process.Id) {
                throw 'Portable PostgreSQL ownership could not be confirmed.'
            }
            & $pgCtl stop -D $pgData -m fast -w
            if ($LASTEXITCODE -ne 0) { throw 'Portable PostgreSQL did not stop.' }
        } else {
            $taskkill = Join-Path $env:SystemRoot 'System32\taskkill.exe'
            & $taskkill /PID $process.Id /T /F | Out-Null
            if ($LASTEXITCODE -ne 0 -and (Get-NexusOwnedProcess $Name)) { throw "Could not stop $Name." }
        }
        Write-Output "Stopped $Name."
    }
    if ($state.ContainsKey($Name)) { $state.Remove($Name); Save-NexusState }
}

function Test-NexusPort([int]$Port) {
    $tcp = [Net.Sockets.TcpClient]::new()
    try { return $tcp.ConnectAsync('127.0.0.1', $Port).Wait(700) -and $tcp.Connected }
    catch { return $false }
    finally { $tcp.Dispose() }
}

function Wait-NexusReady([string]$Name, [scriptblock]$Check) {
    for ($attempt = 0; $attempt -lt 25; $attempt++) {
        if (!(Get-NexusOwnedProcess $Name)) { throw "$Name exited during startup. Check $runtime\$Name.err.log." }
        try { if (& $Check) { return } } catch { }
        Start-Sleep -Milliseconds 450
    }
    throw "$Name did not become ready. Check $runtime\$Name.err.log."
}

function Invoke-NexusDatabaseProbe([switch]$Connect) {
    $probe = @'
import json
import sys

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text

from nexusrag.config.settings import Settings
from nexusrag.repositories.database import Database

try:
    settings = Settings()
    url = settings.db_url()
    if url is None or not settings.auth_enabled:
        print(json.dumps({"result": "configuration"}))
    elif sys.argv[-1] == "config":
        print(json.dumps({"result": "configured", "portable": url.host in {"127.0.0.1", "localhost"} and url.port == 55432,
                          "frontend_allowed": sys.argv[-2] in settings.frontend_origins}))
    else:
        database = Database(url)
        try:
            with database.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                current = set(MigrationContext.configure(connection).get_current_heads())
                latest = set(ScriptDirectory.from_config(Config("alembic.ini")).get_heads())
                print(json.dumps({"result": "ready" if current == latest else "migration"}))
        finally:
            database.close()
except Exception:
    print(json.dumps({"result": "unavailable"}))
'@
    Push-Location -LiteralPath $backend
    try {
        $argument = if ($Connect) { 'connect' } else { 'config' }
        $result = $probe | & $python - $frontendUrl $argument
        if ($LASTEXITCODE -ne 0 -or !$result) { throw 'Could not run the database configuration check.' }
        return $result | ConvertFrom-Json
    } finally { Pop-Location }
}

try {
    if (Test-Path -LiteralPath $statePath) {
        $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json -AsHashtable
    }
    if ($Action -eq 'Status') {
        foreach ($name in $order) {
            $running = Get-NexusOwnedProcess $name
            if ($running) { Write-Output "$name is running under NexusRAG (PID $($running.Id))." }
            elseif ($name -eq 'postgres' -and (Test-NexusPort 55432)) { Write-Output 'PostgreSQL port 55432 is listening outside this script.' }
            elseif ($name -eq 'api' -and (Test-NexusPort $ApiPort)) { Write-Output "API port $ApiPort is listening outside this script." }
            elseif ($name -eq 'frontend' -and (Test-NexusPort $FrontendPort)) { Write-Output "Frontend port $FrontendPort is listening outside this script." }
            else { Write-Output "$name has no running script-owned process." }
        }
        return
    }
    if ($Action -eq 'Stop') {
        foreach ($name in $order) { Stop-NexusProcess $name }
        if (Test-NexusPort 55432) { Write-Output 'PostgreSQL on port 55432 is still listening outside this script.' }
        return
    }

    if (!(Test-Path -LiteralPath $python)) { throw 'Set up the backend virtual environment first.' }
    $node = (Get-Command node.exe).Source
    if (!(Test-Path -LiteralPath (Join-Path $frontend 'node_modules\vite\bin\vite.js'))) {
        throw 'Install the frontend dependencies with npm ci first.'
    }
    $configuration = Invoke-NexusDatabaseProbe
    if ($configuration.result -ne 'configured') { throw 'Configure the PostgreSQL URL and JWT key in backend/.env.' }
    if (!$configuration.frontend_allowed) { throw "Include $frontendUrl in NEXUSRAG_CORS_ORIGINS before starting." }
    foreach ($portEntry in @{ api = $ApiPort; frontend = $FrontendPort }.GetEnumerator()) {
        if (!(Get-NexusOwnedProcess $portEntry.Key) -and (Test-NexusPort $portEntry.Value)) {
            throw "Port $($portEntry.Value) is already in use outside this script."
        }
    }

    $started = @()
    try {
        if ($configuration.portable -and !(Test-NexusPort 55432) -and
            (Test-Path -LiteralPath $pgCtl) -and (Test-Path -LiteralPath (Join-Path $pgData 'PG_VERSION'))) {
            & $pgCtl start -w -D $pgData -l (Join-Path $local 'postgres-managed.log') -o '-h 127.0.0.1 -p 55432'
            if ($LASTEXITCODE -ne 0) { throw 'Portable PostgreSQL failed to start.' }
            $pidValue = Get-Content -LiteralPath $pgPid -TotalCount 1
            Record-NexusProcess 'postgres' (Get-Process -Id ([int]$pidValue)) $pgServer
            $started += 'postgres'
        }
        $database = Invoke-NexusDatabaseProbe -Connect
        if ($database.result -eq 'migration') {
            throw 'Apply Alembic upgrade head to the configured database before starting services.'
        }
        if ($database.result -ne 'ready') { throw 'PostgreSQL is unavailable. Check the configured server and application credentials.' }

        foreach ($name in @('api', 'frontend', 'worker')) {
            if (Get-NexusOwnedProcess $name) { continue }
            $executable = if ($name -eq 'frontend') { $node } else { $python }
            $directory = if ($name -eq 'frontend') { $frontend } else { $backend }
            $arguments = switch ($name) {
                'api' { @('-m','uvicorn','nexusrag.main:create_app','--factory','--host','127.0.0.1','--port',"$ApiPort",'--no-access-log','--no-proxy-headers') }
                'frontend' { @('node_modules/vite/bin/vite.js','--port',"$FrontendPort",'--strictPort') }
                'worker' { @('-m','nexusrag.ingestion.worker') }
            }
            $parameters = @{
                FilePath = $executable
                ArgumentList = $arguments
                WorkingDirectory = $directory
                WindowStyle = 'Hidden'
                RedirectStandardOutput = (Join-Path $runtime "$name.out.log")
                RedirectStandardError = (Join-Path $runtime "$name.err.log")
                PassThru = $true
            }
            if ($name -eq 'frontend') {
                $parameters.Environment = @{ NEXUSRAG_VITE_PORT = $null }
                if ($FrontendPort -ne 5173) { $parameters.Environment.NEXUSRAG_VITE_PORT = "$FrontendPort" }
                if ($ApiPort -ne 8000) { $parameters.Environment.VITE_API_BASE_URL = $apiUrl }
            }
            $process = Start-Process @parameters
            try { Record-NexusProcess $name $process $executable }
            catch {
                if (!$process.HasExited) { $process.Kill($true) }
                throw
            }
            $started += $name
        }
        Wait-NexusReady 'api' { (Invoke-WebRequest "$apiUrl/ready" -TimeoutSec 2).StatusCode -eq 200 }
        Wait-NexusReady 'frontend' { (Invoke-WebRequest $frontendUrl -TimeoutSec 2).StatusCode -eq 200 }
        Wait-NexusReady 'worker' { Select-String -LiteralPath (Join-Path $runtime 'worker.out.log') -SimpleMatch 'NexusRAG ingestion worker started.' -Quiet }
    } catch {
        foreach ($name in $order) {
            if ($name -in $started) { Stop-NexusProcess $name }
        }
        throw
    }
    Write-Output "NexusRAG is ready at $frontendUrl. Logs are under $runtime."
} finally { $runtimeLock.Dispose() }
