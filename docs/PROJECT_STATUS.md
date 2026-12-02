# Project status

**Phase 0 complete · 2 December 2026**

Phase 0 includes a runnable FastAPI and React monorepo, checked dependency locks, a local integration script, and a Windows/Linux CI definition. Phase 1 is pending. See the [roadmap](ROADMAP.md) for the later phases.

## Verification on Windows

| Check | Result |
| --- | --- |
| Python install and `pip check` | Installed from pinned requirements and locally downloaded wheels. `pip check` found no broken requirements. |
| FastAPI process and `GET /health` | Uvicorn started on `127.0.0.1:8000`. The live route returned HTTP 200 and `{"status":"ok","service":"nexusrag-api","version":"0.1.0"}`. |
| OpenAPI and logging | Live `/openapi.json` included `GET /health`, `/docs` returned HTTP 200, and a live JSON access event contained the route, status, and request ID. |
| Vite process and PowerShell smoke script | Vite started on `127.0.0.1:5173`. The script confirmed both servers and the configured CORS response. |
| Live browser integration | Headless Chrome rendered the real health response, showed a connection failure when the browser blocked the request, then received a fresh HTTP 200 and showed Connected after Retry. |
| Pytest | 9 passed, covering health, OpenAPI, environment configuration, CORS, and error handling. |
| Vitest | 4 passed across 2 files, covering API validation and the connection state transitions. |
| ESLint and TypeScript | `npm run lint` and `npm run typecheck` exited successfully. |
| Production frontend build | `npm run build` generated `frontend/dist` with Vite 8.4.1. |
| Git and dependency inventory | Git ignores local settings, the virtual environment, build output, and sample private-key paths while retaining `.env.example` files. The npm lockfile contains the expected Linux native package entries. |

## Verified environment

| Tool | Version and notes |
| --- | --- |
| Windows and shell | Windows 11 23H2 x64, build `22631.5624`, with PowerShell `7.6.10`. [Windows release build mapping](https://learn.microsoft.com/en-us/windows/release-health/windows11-release-information) |
| Python and pip | CPython `3.13.18`, pip `26.3`. Python was initially off PATH and no usable interpreter was found. The checked portable archive and virtual environment live in the workspace. [Astral portable build release](https://github.com/astral-sh/python-build-standalone/releases/tag/20261201) |
| Node and npm | Node `22.19.0`, system npm `10.9.3`. A workspace-cached npm 11 resolved dependencies after npm 10 crashed during initial resolution. npm 10 then completed `npm ci` from the resulting lockfile. |
| Git | Git `2.51.0.windows.1`. |
| Docker | Docker CLI `29.10.1`, Compose `v5.8.1`. The daemon pipe was unavailable and the sandbox could not read the Docker client configuration. |
| Browser | Chrome `158.0.8127.107`, used in headless mode. |
| Main application packages | FastAPI `0.165.0`, Uvicorn `0.55.0`, React `19.3.1`, TypeScript `5.9.3`, Vite `8.4.1`, and Tailwind CSS `4.3.5`. |

## Commands executed

- Environment and repository inspection used `Get-Location`, `Get-ChildItem`, `Get-Command`, `python --version`, `py --list`, `node --version`, `npm --version`, `git --version`, `docker --version`, `docker compose version`, `docker info`, and `git status`.
- Portable Python setup used `Invoke-RestMethod`, `Invoke-WebRequest`, `Get-FileHash`, and .NET archive extraction. `tar.exe` was unavailable. `python.exe -m venv .venv` created the dedicated environment.
- Backend installation used `pip download --only-binary :all:` and `pip install --no-index --find-links .\.local\wheels -r .\backend\requirements-dev.txt`. Backend verification used `python -m pip check` and `python -m pytest` through `.venv\Scripts\python.exe`.
- Frontend setup used `npm.cmd install --save-exact`, `npm.cmd exec --package=npm@11 -- npm install --save-dev --save-exact`, and `npm.cmd ci --offline --ignore-scripts` from `frontend/`. Verification used `npm.cmd run lint`, `npm.cmd test`, `npm.cmd run typecheck`, and `npm.cmd run build`.
- The live check launched `python -m uvicorn nexusrag.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log` and `node node_modules/vite/bin/vite.js` in their respective working directories. It ran `scripts/smoke.ps1` and drove Chrome through its local DevTools interface. A parent-directory PostCSS configuration interfered with the first frontend build and browser check. The Vite config now isolates project CSS processing, and the subsequent checks passed.
- `git init --initial-branch=main`, `git check-ignore`, `git status --short --untracked-files=all`, and `git remote -v` verified the local repository. The empty sandbox-owned Git metadata was moved aside, and the new `.git` belongs to the workspace user.

## Pending work and limitations

- The health endpoint checks the FastAPI process. Backend readiness checks and persistent services arrive with PostgreSQL and pgvector in Phase 1.
- The UI checks on initial load and on explicit refresh or retry. Interactive Swagger UI uses a public CDN for its assets, while the OpenAPI JSON is local.
- The repository defines Windows and Linux GitHub Actions jobs. Verification ran on the local Windows host. Hosted workflow execution remains pending because the repository has stayed local.
- Docker container and database provisioning are deferred until the project needs them. Authentication, document ingestion, retrieval, incident handling, agent tools, and the administration dashboard are future roadmap items.
