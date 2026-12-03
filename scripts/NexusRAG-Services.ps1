[CmdletBinding()]
param([Parameter(Mandatory)][ValidateSet('Start','Status','Stop','RestartApi')][string]$Action, [int]$ApiPort, [int]$FrontendPort)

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
$order = @('embedding', 'worker', 'frontend', 'api', 'postgres')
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
    $deadline = [DateTime]::UtcNow.AddSeconds(90)
    while ([DateTime]::UtcNow -lt $deadline) {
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
from nexusrag.embeddings.cache import cached, model_directory
from nexusrag.repositories.database import Database

try:
    settings = Settings()
    url = settings.db_url()
    if url is None or not settings.auth_enabled:
        print(json.dumps({"result": "configuration"}))
    elif sys.argv[-1] == "config":
        loopback_port = (url.port or 5432) if url.host in {"127.0.0.1", "localhost"} else None
        print(json.dumps({"result": "configured", "portable": loopback_port == 55432, "loopback_port": loopback_port,
                          "frontend_allowed": sys.argv[-2] in settings.frontend_origins,
                          "embeddings": settings.embeddings_enabled}))
    else:
        database = Database(url)
        try:
            with database.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                current = set(MigrationContext.configure(connection).get_current_heads())
                latest = set(ScriptDirectory.from_config(Config("alembic.ini")).get_heads())
                compatible = current in (latest, {"20261202_0003"}) or (
                    not settings.embeddings_enabled and current == {"20261202_0002"}
                )
                vector = not settings.embeddings_enabled or connection.scalar(text(
                    "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')"
                ))
                result = "ready" if compatible and vector else "migration"
                if result == "ready" and settings.embeddings_enabled and not cached(model_directory(settings)):
                    result = "model"
                print(json.dumps({"result": result}))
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
    $configuration = if (Test-Path -LiteralPath $python) { Invoke-NexusDatabaseProbe }
    if ($Action -eq 'Status') {
        foreach ($name in $order) {
            $running = Get-NexusOwnedProcess $name
            if ($running) { Write-Output "$name is running under NexusRAG (PID $($running.Id))." }
            elseif ($name -eq 'postgres' -and $configuration.loopback_port) {
                $databasePort = $configuration.loopback_port
                if (Test-NexusPort $databasePort) {
                    Write-Output "Configured PostgreSQL port $databasePort is listening outside this script."
                } else {
                    Write-Output "Configured PostgreSQL port $databasePort is not listening."
                }
            }
            elseif ($name -eq 'api' -and (Test-NexusPort $ApiPort)) { Write-Output "API port $ApiPort is listening outside this script." }
            elseif ($name -eq 'frontend' -and (Test-NexusPort $FrontendPort)) { Write-Output "Frontend port $FrontendPort is listening outside this script." }
            else { Write-Output "$name has no running script-owned process." }
        }
        return
    }
    if ($Action -eq 'Stop') {
        foreach ($name in $order) { Stop-NexusProcess $name }
        if ($configuration.loopback_port -and (Test-NexusPort $configuration.loopback_port)) {
            Write-Output "Configured PostgreSQL port $($configuration.loopback_port) is still listening outside this script."
        }
        return
    }

    if (!(Test-Path -LiteralPath $python)) { throw 'Set up the backend virtual environment first.' }
    $restartApi = $Action -eq 'RestartApi'
    if (!$restartApi) { $node = (Get-Command node.exe).Source }
    if (!$restartApi -and !(Test-Path -LiteralPath (Join-Path $frontend 'node_modules\vite\bin\vite.js'))) {
        throw 'Install the frontend dependencies with npm ci first.'
    }
    if ($configuration.result -ne 'configured') { throw 'Configure the PostgreSQL URL and JWT key in backend/.env.' }
    if (!$configuration.frontend_allowed) { throw "Include $frontendUrl in NEXUSRAG_CORS_ORIGINS before starting." }
    $ports = if ($restartApi) { @{ api = $ApiPort } } else { @{ api = $ApiPort; frontend = $FrontendPort } }
    foreach ($portEntry in $ports.GetEnumerator()) {
        if (!(Get-NexusOwnedProcess $portEntry.Key) -and (Test-NexusPort $portEntry.Value)) {
            throw "Port $($portEntry.Value) is already in use outside this script."
        }
    }

    $started = @()
    try {
        if (!$restartApi -and $configuration.portable -and !(Test-NexusPort 55432) -and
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
        if ($database.result -eq 'model') { throw 'Prepare the pinned model with python -m nexusrag.embeddings.cache from backend.' }
        if ($database.result -ne 'ready') {
            if ($configuration.loopback_port -eq 55433) {
                throw 'PostgreSQL on port 55433 is unavailable. Check the existing pgvector container and the application credentials.'
            }
            throw 'PostgreSQL is unavailable. Check the configured server and application credentials.'
        }

        if ($restartApi) {
            Stop-NexusProcess 'api'
            $services = @('api')
        } else {
            $services = @('api', 'frontend', 'worker')
            if ($configuration.embeddings) { $services += 'embedding' }
        }
        foreach ($name in $services) {
            if (Get-NexusOwnedProcess $name) { continue }
            $executable = if ($name -eq 'frontend') { $node } else { $python }
            $directory = if ($name -eq 'frontend') { $frontend } else { $backend }
            $arguments = switch ($name) {
                'api' { @('-m','uvicorn','nexusrag.main:create_app','--factory','--host','127.0.0.1','--port',"$ApiPort",'--no-access-log','--no-proxy-headers') }
                'frontend' { @('node_modules/vite/bin/vite.js','--port',"$FrontendPort",'--strictPort') }
                'worker' { @('-m','nexusrag.ingestion.worker') }
                'embedding' { @('-m','nexusrag.embeddings.worker') }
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
        if ($restartApi) {
            Write-Output "NexusRAG API is ready at $apiUrl."
            return
        }
        Wait-NexusReady 'frontend' { (Invoke-WebRequest $frontendUrl -TimeoutSec 2).StatusCode -eq 200 }
        Wait-NexusReady 'worker' { Select-String -LiteralPath (Join-Path $runtime 'worker.out.log') -SimpleMatch 'NexusRAG ingestion worker started.' -Quiet }
        if ($configuration.embeddings) {
            Wait-NexusReady 'embedding' { Select-String -LiteralPath (Join-Path $runtime 'embedding.out.log') -SimpleMatch 'NexusRAG embedding worker started.' -Quiet }
        }
    } catch {
        foreach ($name in $order) {
            if ($name -in $started) { Stop-NexusProcess $name }
        }
        throw
    }
    Write-Output "NexusRAG is ready at $frontendUrl. Logs are under $runtime."
} finally { $runtimeLock.Dispose() }
