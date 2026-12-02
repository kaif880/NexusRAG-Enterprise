# NexusRAG Enterprise repository instructions

## Scope and architecture

- Read `docs/PROJECT_STATUS.md` and `docs/ROADMAP.md` before changing phase scope. Update status with the checks you actually ran and any remaining gaps.
- Keep `frontend/` and the modular FastAPI backend in this monorepo. Add a module when a feature needs it. Place deployment assets in `infrastructure/`, shared PowerShell utilities in `scripts/`, and Python tests in `tests/backend/`. Keep frontend tests beside their source.
- Put HTTP routes and transport concerns in `backend/nexusrag/api/`, configuration in `config/`, and public request and response contracts in `schemas/`. Add `services/` for business workflows, `models/` for ORM models, `repositories/` for persistence operations, and `security/` for identity and authorization as features arrive. Routes call services. Services own use cases and call repositories. Keep ORM objects out of API contracts.
- Preserve `GET /health` as a lightweight, unversioned process liveness probe. Mount future business routes under `/api/v1` and coordinate public contract changes with the frontend and OpenAPI. Reuse the shared frontend API client for backend calls.

## Engineering and verification

- Support Python 3.13 and Node.js 22 LTS on Windows PowerShell and Linux CI. Document dependencies and run commands that use the workspace virtual environment. Update the Python requirements and npm lockfile when changing dependencies.
- Validate external input at the API boundary and apply authorization in the backend before accessing domain resources. Keep environment configuration typed and reject broad CORS defaults.
- Keep credentials out of source, example configuration, browser bundles, logs, and test data. Preserve request ID correlation and sanitized error responses. Log operation metadata with the application logger.
- Add tests for new behavior and regressions. Run `python -m pytest` using the project Python environment. From `frontend/`, run `npm run lint`, `npm test`, and `npm run build`. Run `scripts/smoke.ps1` with both local servers running when changing integration behavior.
- Record architectural decisions in `docs/DECISIONS.md` when they affect service boundaries, contracts, dependencies, or deployment. Keep setup instructions synchronized with the commands that work.
