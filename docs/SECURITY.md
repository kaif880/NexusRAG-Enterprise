# Security

## Phase 2 identity controls

- Passwords use salted Argon2id with 64 MiB of memory, three iterations, and parallelism two. The API returns the same credential failure for unknown email, incorrect password, and disabled accounts. A dummy hash keeps unknown-email verification on the same password-check path. The initial administrator is created through an interactive terminal, with no seeded password.
- The JWT uses HS256 with an environment-provided signing key and validates issuer, audience, subject, session family, issuance, and expiry. Access tokens live in React memory. The API rechecks the session family and the user's current roles for protected calls.
- Refresh tokens contain 48 random bytes. PostgreSQL stores SHA-256 digests. Each successful refresh invalidates the previous digest without extending the absolute session lifetime. Reuse revokes the entire family. Logout clears the cookie and revokes the family, while account deactivation revokes all of that user's sessions.
- The refresh cookie is HttpOnly, host-only, and `SameSite=Strict`, with path `/api/v1/auth`. Production adds `Secure` and a `__Secure-` prefix. Credentialed CORS uses explicit frontend origins. Login, refresh, and logout require that exact `Origin` and `X-CSRF-Protection: 1`. Both application origins must remain same-site for the Strict cookie to work.
- Only administrators can change users, roles, and departments or view security audit events. Audit records include actor, target when available, action, outcome, timestamp, and request ID. Unknown users and unauthenticated cookie-origin denials have no actor. Logs omit passwords, tokens, authorization headers, and request bodies.

### Configuration

| Setting | Use |
| --- | --- |
| `NEXUSRAG_DATABASE_URL` | `postgresql+psycopg` URL with a host and database. Store as a secret and URL-encode embedded credentials. |
| `NEXUSRAG_JWT_SECRET` | Random signing key with at least 32 bytes. |
| `NEXUSRAG_ENVIRONMENT` | `development` allows loopback HTTP cookies. `production` requires an explicit HTTPS frontend origin and enables Secure cookies. |
| `NEXUSRAG_CORS_ORIGINS` | JSON array of exact trusted frontend origins. The local default is `["http://127.0.0.1:5173"]`. |
| `NEXUSRAG_ACCESS_TTL_SECONDS` | Access JWT lifetime, 300 seconds by default. |
| `NEXUSRAG_SESSION_TTL_SECONDS` | Absolute refresh family lifetime, 604800 seconds by default. |
| `NEXUSRAG_EXPOSE_DOCS` | Set to `false` when the deployment should hide the OpenAPI and Swagger routes. |
| `NEXUSRAG_TEST_SERVER_URL` | Optional integration test maintenance URL. Use a separate local cluster and test-only role with `CREATEDB`. |

### Deployment limits

The in-memory login limiter allows five attempts per normalized email and twenty per peer connection address in a 60-second window per API process. Restarting the process resets counters. The local startup command disables proxy header interpretation so caller-supplied forwarding headers do not determine the key. Multiple workers or replicas need a shared limiter and a verified trusted-proxy configuration.

The application uses a native browser lock where available to serialize cookie operations between same-origin tabs. Concurrent rotations from separate origins or clients can cause family revocation and require a new sign-in. Deploy with HTTPS at trusted infrastructure and keep database and JWT secrets out of build-time frontend variables. Configure separate database migration and runtime privileges, retention for sessions and audit events, and independent audit shipping before a production deployment. Audit rows can still be modified by a privileged database operator.

## Implemented in Phase 0

- **Local listeners.** The documented server commands bind to `127.0.0.1`.
- **Browser access.** CORS specifies an exact origin allowlist, allows `GET`, and disables credentialed cross-origin requests. An empty allowlist disables cross-origin reads. CORS governs browser access to responses. Any caller with network access can request this public endpoint directly.
- **Configuration.** Backend settings are validated at startup. `.env.example` files contain public development defaults. Vite exposes `VITE_` values to browser code, so these variables are public configuration. Use server-side environment injection for future credentials.
- **Errors and logging.** The API assigns a request UUID, responds with a sanitized error, and logs method, route template, status, and duration. Unexpected errors include the exception class in the log. Bodies, raw URLs, query strings, and exception messages are omitted from application request logs. The run command disables Uvicorn access logs.
- **Repository and CI.** Ignore local environment files, common private key files, caches, and build output. Package installation uses exact versions. The workflow requests read-only repository permissions and disables persisted checkout credentials.

## Before handling enterprise data

Apply authenticated authorization to API and retrieval operations. Scope records and documents to the current user or tenant. Restrict OpenAPI exposure with `NEXUSRAG_EXPOSE_DOCS=false` where appropriate. Terminate HTTPS at trusted infrastructure and verify deployment settings before external exposure. Use harmless data in portfolio demos.

Treat uploaded and retrieved text as untrusted data. Future tools should expose narrow, validated actions, use limited credentials, and require human approval for impactful changes. Recheck authorization when an approved action is executed and write an audit event linked to the request.
