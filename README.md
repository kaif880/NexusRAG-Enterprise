# NexusRAG Enterprise

Secure Agentic AI for Enterprise Knowledge & IT Operations

NexusRAG Enterprise is a computer science portfolio project for Capgemini 2027 campus recruitment. Phase 0 delivers a React client that checks a real FastAPI service, along with configuration, tests, and CI. The planned knowledge retrieval and IT operations features are in the [roadmap](docs/ROADMAP.md).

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

The frontend checks the backend when it opens. Use **Check again** to request fresh status or **Retry** after a failure. Press `Ctrl+C` in each terminal to stop the servers.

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
