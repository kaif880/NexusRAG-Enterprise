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

## Database and identity

- Use PostgreSQL with psycopg, SQLAlchemy sessions, and checked-in Alembic revisions. Keep `/health` dependency-free and use `/ready` for database connectivity. Test migrations on fresh scratch databases from `NEXUSRAG_TEST_SERVER_URL` only. Database tests must never downgrade a database that contains project data.
- Enforce permissions from current database state on every protected API call. Any administrator mutation and administrator initialization must take the same transaction-scoped PostgreSQL advisory lock before checking the last-admin invariant. Audit permission denials and successful mutations without logging credential or request-body data.
- Keep access tokens in memory and refresh tokens in an HttpOnly cookie. Persist only refresh-token hashes on the server. Keep exact frontend origin and CSRF checks on cookie-authenticated writes, including login, rotation, and logout. Preserve the development loopback and production HTTPS distinction.

## Document ingestion

- Apply the same collection and document authorization to lists, statistics, versions, previews, chunks, and original downloads. Authorize both objects when crossing an ID boundary. Keep scoped grants and upload rights separate.
- Use UUID-derived private storage paths and bounded parsing subprocesses. Treat filenames and extracted text as untrusted data. Keep log and audit events free of file contents. Publish a replacement only after the chunks and successful job state commit.
- Verify migration and ingestion changes against isolated PostgreSQL databases and separate `.local` storage roots. Keep user data, originals, runtime state, and verification captures out of Git.

## Embeddings and retrieval

- Use the pinned local MiniLM ONNX export, CPU wheels, and data-only caches under `.local`. Keep tokenizer limits and embedding dimensions verified. Preserve published chunks when preparing token-bounded passages.
- Index current published versions through leased jobs. Apply collection scope, document scope, publication, and archival predicates inside vector SQL. Never log query text, passages, or vectors.
- Run vector migration and model tests on disposable PostgreSQL databases with pgvector. Use the synthetic retrieval fixture for evaluation and report measured exact and HNSW results separately. Obtain owner approval before switching a configured development database.
