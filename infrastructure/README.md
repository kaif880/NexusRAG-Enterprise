# Infrastructure

Phase 0 runs as two local processes. FastAPI listens on `127.0.0.1:8000` and the Vite development server listens on `127.0.0.1:5173`. CI checks both packages from `.github/workflows/ci.yml`.

Add the Docker Compose configuration when the project introduces PostgreSQL and pgvector. Define the database volume, health check, and application and migration connections at that point. See the [roadmap](../docs/ROADMAP.md).
