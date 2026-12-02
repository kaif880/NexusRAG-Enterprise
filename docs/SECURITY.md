# Security

## Implemented in Phase 0

- **Local listeners.** The documented server commands bind to `127.0.0.1`.
- **Browser access.** CORS specifies an exact origin allowlist, allows `GET`, and disables credentialed cross-origin requests. An empty allowlist disables cross-origin reads. CORS governs browser access to responses. Any caller with network access can request this public endpoint directly.
- **Configuration.** Backend settings are validated at startup. `.env.example` files contain public development defaults. Vite exposes `VITE_` values to browser code, so these variables are public configuration. Use server-side environment injection for future credentials.
- **Errors and logging.** The API assigns a request UUID, responds with a sanitized error, and logs method, route template, status, and duration. Unexpected errors include the exception class in the log. Bodies, raw URLs, query strings, and exception messages are omitted from application request logs. The run command disables Uvicorn access logs.
- **Repository and CI.** Ignore local environment files, common private key files, caches, and build output. Package installation uses exact versions. The workflow requests read-only repository permissions and disables persisted checkout credentials.

## Before handling enterprise data

Apply authenticated authorization to API and retrieval operations. Scope records and documents to the current user or tenant. Restrict OpenAPI exposure with `NEXUSRAG_EXPOSE_DOCS=false` where appropriate. Terminate HTTPS at trusted infrastructure and verify deployment settings before external exposure. Use harmless data in portfolio demos.

Treat uploaded and retrieved text as untrusted data. Future tools should expose narrow, validated actions, use limited credentials, and require human approval for impactful changes. Recheck authorization when an approved action is executed and write an audit event linked to the request.
