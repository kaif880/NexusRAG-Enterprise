# Architecture decisions

## 001 · Modular monorepo

Keep the React client and a single FastAPI backend in one repository. A contract change, its caller, and its tests can evolve in the same review. Create service and repository packages with the first domain use case that needs them.

## 002 · Stable liveness route

Keep `GET /health` outside `/api/v1` so process monitoring can continue while business API versions evolve. Return a small typed body and use `Cache-Control: no-store` so retry checks reach the process.

## 003 · Explicit browser origin

Use distinct loopback ports and a single allowed browser origin by default. This exercises CORS on the real integration path and makes a port or hostname mismatch visible. Start both servers on `127.0.0.1` and keep Vite's port strict so the server cannot silently pick a different origin.

## 004 · Typed settings and one error contract

Use Pydantic Settings for environment configuration and FastAPI schemas for response contracts and OpenAPI. Centrally handle HTTP, validation, and unexpected application errors. Generate a server-side request UUID to connect a client failure to structured logs without exposing submitted values or exception text.

## 005 · Local and reproducible by default

Install Python packages in a dedicated virtual environment from exact runtime and test requirements and install frontend dependencies from `package-lock.json`. Run Phase 0 without databases or provider accounts so a reviewer can launch it with Python and Node.js alone. Add infrastructure when the feature that needs it is implemented.
