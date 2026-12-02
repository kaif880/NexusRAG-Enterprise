# NexusRAG Enterprise

Secure Agentic AI for Enterprise Knowledge & IT Operations

NexusRAG Enterprise is a computer science portfolio project for Capgemini 2027 campus recruitment. Phase 2 adds PostgreSQL-backed sign-in, role-based access, user and department management, and a security audit log to the existing workspace. Document ingestion, retrieval, incidents, and agent workflows remain previews. See the [roadmap](docs/ROADMAP.md).

## Run on Windows PowerShell

Use Python 3.13, Node.js 22.13 or later in the 22 LTS line, npm, and PostgreSQL 17. The recommended database setup uses Docker Desktop with Linux containers and the Compose file in `infrastructure/`. An existing local PostgreSQL instance works for the Phase 2 schema. The API and frontend bind to loopback and require no paid services.

From the repository root, create the virtual environment and install the pinned dependencies. Public PyPI and npm registry access is needed for a fresh install.

```powershell
Set-Location 'D:\NexusRAG-Enterprise'
$projectPython = 'python'  # Set to the absolute path to Python 3.13 if it is off PATH.
& $projectPython --version
& $projectPython -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-dev.txt
npm.cmd --prefix .\frontend ci --ignore-scripts
```

If you are using the workspace-local portable Python created during verification, set `$projectPython = '.\.local\runtime\python\python.exe'` before creating the environment. If `.venv` already exists, use its interpreter directly. The commands do not require PowerShell activation or an execution policy change.

### Start PostgreSQL on a fresh Compose volume

Start Docker Desktop and confirm `docker info` can reach its daemon. Run the following from the repository root in the same terminal you will use for the API. The generated database password initializes a **fresh** Compose volume. For an existing volume, use its original database password. Keep any saved configuration in an ignored `backend/.env` or a secret manager.

```powershell
$env:POSTGRES_PASSWORD = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
$env:NEXUSRAG_JWT_SECRET = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
docker compose -f .\infrastructure\compose.yaml up -d --wait
$env:NEXUSRAG_DATABASE_URL = 'postgresql+psycopg://nexusrag_local:' + $env:POSTGRES_PASSWORD + '@127.0.0.1:5432/nexusrag'
```

If Docker is unavailable, see the Windows PostgreSQL setup in [infrastructure](infrastructure/README.md). Use the same application commands below with the resulting database URL.

### Resume the portable database in this workspace

The Phase 2 verification workspace has a portable PostgreSQL cluster on `127.0.0.1:55432` and a separate migrated development database. Its generated application configuration is in ignored `backend/.env`. If the cluster has stopped, run the following from the repository root. This workspace-specific path is created during local verification. Fresh checkouts can use Compose or an installed PostgreSQL server.

```powershell
$pgRoot = (Resolve-Path '.\.local\postgres17').ProviderPath
$pgCtl = Join-Path $pgRoot 'bin\pg_ctl.exe'
$pgData = Join-Path $pgRoot 'phase2-data'
& $pgCtl status -D $pgData
if ($LASTEXITCODE -ne 0) {
    & $pgCtl start -w -D $pgData -l (Join-Path $pgRoot 'phase2-postgres.log') -o '-h 127.0.0.1 -p 55432'
}
```

### Migrate and initialize the administrator

Run from the repository root. `init-admin` prompts for an email with a standard domain, a display name, and a password of 12 to 128 characters. Use an email like `admin@example.com` for local testing. The password is entered twice with terminal echo disabled. The command identifies invalid fields and refuses to create a second active administrator.

```powershell
.\.venv\Scripts\python.exe -m alembic -c .\backend\alembic.ini upgrade head
.\.venv\Scripts\python.exe -m alembic -c .\backend\alembic.ini current
Push-Location .\backend
try { ..\.venv\Scripts\python.exe -m nexusrag.cli init-admin } finally { Pop-Location }
```

Configure overrides with environment variables or the ignored files `backend/.env` and `frontend/.env.local`. Examples are committed beside each app. Restart the affected dev server after a change. Vite reads the API URL when building the production bundle.

In terminal 1, start the backend from the repository root.

```powershell
Set-Location 'D:\NexusRAG-Enterprise'
.\.venv\Scripts\python.exe -m uvicorn nexusrag.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

In terminal 2, start the frontend.

```powershell
Set-Location 'D:\NexusRAG-Enterprise'
npm.cmd --prefix .\frontend run dev
```

| Service | URL |
| --- | --- |
| Frontend | <http://127.0.0.1:5173> |
| API liveness | <http://127.0.0.1:8000/health> |
| Database readiness | <http://127.0.0.1:8000/ready> |
| Interactive API docs | <http://127.0.0.1:8000/docs> |
| OpenAPI JSON | <http://127.0.0.1:8000/openapi.json> |

Use the exact frontend URL in the table. `localhost` is a different browser origin from `127.0.0.1`. Keep `NEXUSRAG_CORS_ORIGINS` in sync if you change the frontend origin. Swagger UI loads its display assets from a public CDN. The OpenAPI JSON is served locally.

Sign in with the administrator you initialized. Use **User Management** to create accounts and assign roles, **Departments** to manage department records, and **Security & Audit** to review events. The shell checks the API when it opens. In Overview, use **Check again** or **Retry** to make a fresh liveness request. Press `Ctrl+C` in each terminal to stop the API and frontend.

Browser verification captures for Phases 1 and 2 are under the Git-ignored `.local/screenshots/` directory. In the Assistant preview you can edit a draft, and the Knowledge Base preview shows the document layout. Sending questions, retrieving citations, and ingesting files require future services.

## Local checks

Run from the repository root. Start both servers before running the smoke check.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest
npm.cmd --prefix .\frontend run lint
npm.cmd --prefix .\frontend test
npm.cmd --prefix .\frontend run typecheck
npm.cmd --prefix .\frontend run build
& .\scripts\smoke.ps1
```

To include the PostgreSQL suite, set `NEXUSRAG_TEST_SERVER_URL` to the local server's `postgres` maintenance database using a test-only role with `CREATEDB` on an isolated development cluster. Use the `postgresql+psycopg` driver and a loopback hostname. The suite creates and cleans up a uniquely named database for each case. With the variable unset, Pytest skips PostgreSQL integration cases. Never point migration downgrade commands at a database containing project data.

## Documentation

- [Architecture and API conventions](docs/ARCHITECTURE.md)
- [Project status and verification](docs/PROJECT_STATUS.md)
- [Roadmap](docs/ROADMAP.md)
- [Architecture decisions](docs/DECISIONS.md)
- [Security](docs/SECURITY.md)
- [Interview learning guide](docs/LEARNING_GUIDE.md)
- [Repository engineering instructions](AGENTS.md)
