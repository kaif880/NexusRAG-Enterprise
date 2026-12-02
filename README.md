# NexusRAG Enterprise

Secure Agentic AI for Enterprise Knowledge & IT Operations

NexusRAG Enterprise is a computer science portfolio project for Capgemini 2027 campus recruitment. Phase 1 delivers a responsive workspace shell with live FastAPI connectivity, keyboard page search, persistent interface preferences, and clearly marked previews of future knowledge and IT operations modules. See the [roadmap](docs/ROADMAP.md) for the service implementation phases.

## Run on Windows PowerShell

Use Python 3.13, Node.js 22.13 or later in the 22 LTS line, and npm. Git is useful for development. The app runs on two loopback ports and needs no Docker daemon, database, API key, or paid service.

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

For configuration overrides, copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local`. The defaults work without the copies. Restart the affected dev server after changing configuration. Vite reads the API URL when building the production bundle.

In terminal 1, start the backend from the repository root.

```powershell
Set-Location 'D:\NexusRAG-Enterprise'
.\.venv\Scripts\python.exe -m uvicorn nexusrag.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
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
| Interactive API docs | <http://127.0.0.1:8000/docs> |
| OpenAPI JSON | <http://127.0.0.1:8000/openapi.json> |

Use the exact frontend URL in the table. `localhost` is a different browser origin from `127.0.0.1`. Keep `NEXUSRAG_CORS_ORIGINS` in sync if you change the frontend origin. Swagger UI loads its display assets from a public CDN. The OpenAPI JSON is served locally.

The shell checks the API when it opens. In Overview, use **Check again** to request fresh status or **Retry** after a failure. Use **Ctrl+K** or **⌘+K** to find workspace and administration pages. The theme, desktop sidebar, and motion controls are in Settings. Press `Ctrl+C` in each terminal to stop the servers.

Phase 1 screenshots are saved locally under `.local/screenshots/phase-1/`. The directory is Git-ignored. In the Assistant preview you can edit a draft, and the Knowledge Base preview shows the document layout. Sending questions, retrieving citations, and ingesting files require the future services.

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

## Documentation

- [Architecture and API conventions](docs/ARCHITECTURE.md)
- [Project status and verification](docs/PROJECT_STATUS.md)
- [Roadmap](docs/ROADMAP.md)
- [Architecture decisions](docs/DECISIONS.md)
- [Security](docs/SECURITY.md)
- [Interview learning guide](docs/LEARNING_GUIDE.md)
- [Repository engineering instructions](AGENTS.md)
