# Project status

**Phase 1 complete · 2 December 2026**

Phase 1 adds the enterprise application shell and 12 routes. It preserves the Phase 0 FastAPI service, validated API client, and network configuration. The local Phase 0 baseline is commit `5f66d21`. Phase 2 is pending. See the [roadmap](ROADMAP.md) for later phases.

## Phase 1 delivery

| Area | Implemented behavior |
| --- | --- |
| Shell | Desktop collapse, mobile drawer, breadcrumbs, active navigation, keyboard page search, and child route error boundaries. |
| Overview | Live API liveness and version, an explicit recheck and retry, workspace preview links, and an empty activity state. |
| AI Assistant | Editable local drafts and clearly labeled examples, with layouts for conversation, history, source citations, and document context. Sending and history are unavailable. |
| Knowledge Base | Collection and metadata columns, processing status layout, document details, and an upload area. Ingestion, search, and filters are unavailable. |
| Settings | Light and dark themes, compact desktop sidebar, and reduced motion persist in this browser. A failed storage write leaves session preferences usable. |
| Other routes | Intelligent Search, Incidents & Tickets, AI Workflows, Approvals, AI Evaluation, Observability, Security & Audit, and User Management are labeled previews. |

The frontend uses React Router `7.18.7`, Lucide `1.86.0`, and Inter `5.3.0` through Fontsource. Package versions are recorded in `frontend/package-lock.json`. See [architecture](ARCHITECTURE.md) for the design tokens, focus behavior, and component hierarchy.

## Phase 1 verification on Windows

| Check | Actual result |
| --- | --- |
| Phase 0 baseline | 9 backend tests and 4 frontend tests passed before implementation. The reviewed Phase 0 files were committed locally. |
| Backend regression | `python -m pytest -o cache_dir=.local/pytest-phase-1` passed all 9 tests. |
| Frontend tests | `npm test` passed all 25 tests across 3 files. Coverage includes all routes, unknown and failed routes, keyboard navigation, drawer interaction, theme and preference persistence, API validation, retry, and preview behavior. |
| TypeScript, lint, and build | `npm run typecheck`, `npm run lint`, and `npm run build` completed successfully. |
| Live API | `scripts/smoke.ps1` verified both live processes and the development CORS response. Chrome received the real `/health` response and recovered after a deliberately blocked request. |
| Chrome layout | All 12 routes were checked at desktop `1440 × 900`, tablet `820 × 1180`, and mobile `390 × 844`. No horizontal overflow or unnamed interactive controls appeared in the accessibility tree checks. |
| Chrome interactions | Verified focus in modal navigation and search, Escape, Tab, keyboard selection, persisted theme and sidebar on reload, direct route loading and recovery, and disabled preview actions. Normal usage produced zero console errors. |

The local browser check ran with `node .local/verify-phase1.mjs`. Screenshots are saved under `.local/screenshots/phase-1/`, which Git ignores.

| Screenshot | View |
| --- | --- |
| `desktop-overview-light.png` | Desktop workspace and live connection |
| `tablet-assistant-dark.png` | Tablet AI Assistant with an example loaded as an editable draft |
| `mobile-knowledge-base-light.png` | Mobile Knowledge Base |
| `mobile-navigation-light.png` | Mobile navigation drawer |

## Phase 1 file inventory

- Added `frontend/public/favicon.svg`.
- Added `frontend/src/app/{modules.ts,routes.tsx,routes.test.tsx}` and `frontend/src/app/shell/{AppShell.tsx,PageSearch.tsx,Sidebar.tsx,shell.css}`.
- Added `frontend/src/components/{Modal.tsx,ui.tsx}`.
- Added `frontend/src/features/{assistant/AssistantPage.tsx,health/HealthProvider.tsx,health/connection.ts,knowledge/KnowledgePage.tsx,overview/OverviewPage.tsx,preferences/PreferencesProvider.tsx,preferences/SettingsPage.tsx,preferences/preferences.ts,preview/ModulePreview.tsx,workspace.css}`.
- Modified `frontend/{index.html,package.json,package-lock.json}`, `frontend/src/{styles.css,app/App.tsx,features/health/BackendStatus.tsx,features/health/BackendStatus.test.tsx}`, `README.md`, and `docs/{ARCHITECTURE.md,DECISIONS.md,LEARNING_GUIDE.md,PROJECT_STATUS.md,ROADMAP.md}`.

## Phase 0 verification on Windows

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

- The health endpoint checks the FastAPI process. Database readiness checks and persistent services are planned for the identity and data phase.
- The UI checks on initial load and on explicit refresh or retry. Interactive Swagger UI uses a public CDN for its assets, while the OpenAPI JSON is local.
- The repository defines Windows and Linux GitHub Actions jobs. Verification ran on the local Windows host. Hosted workflow execution remains pending because the repository has stayed local.
- Global search indexes page names and descriptions. Document search, identity and role access, ingestion, AI responses, ticket operations, approval execution, and telemetry require future services.
- Hosted production needs an SPA fallback for deep links. Browser checks used local Chrome and targeted keyboard and accessibility tree checks.
