# Security

## Phase 10A worker authorization

PostgreSQL row policies constrain the enrolled MCP login before a tool or ORM query can read domain rows. Each read transaction binds the verified caller's user ID and opaque refresh-session family using SQL parameters. A security-definer policy checks that the pair matches an active, unexpired session and derives the caller's current department and role in PostgreSQL. Raw refresh-session rows, credentials, worker enrollment, audit history, approval data and unneeded version and job metadata are outside the worker grants. Document reads require both collection and document visibility. Content queries are restricted to current published versions. Incident rows follow department scope, and worker history exposes resolution rows. The API separately rechecks permissions and citations before accepting worker results.

The session family is a capability for the lifetime of the active session. A compromised worker that acquires another caller's live family ID and user ID can reuse that scope until revocation or expiry. Application role ownership and database administration remain trusted. Table statistics, timing, and shared infrastructure may expose side channels. The dedicated login remains read-only for application objects.

The worker environment is allowlisted. The Python audit hook restricts ordinary file opens to read-only runtime and model paths and denies Python socket connections and process launches. Native libpq uses the configured numeric loopback database. Windows Job Objects and POSIX resource limits continue to bound process resources. Native code, same-OS-user process access, and OS networking remain outside the Python policy. An enforced Windows AppContainer or separately ACL-scoped service identity would require deployment-specific read grants and controlled database connectivity. On Linux, a dedicated UID and mount and network namespaces can isolate the worker. Systemd sandbox directives or Landlock can contribute to that boundary. Landlock TCP rules are port-based. Full OS isolation has not been deployed or verified. [Windows AppContainer isolation](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation) · [Linux Landlock](https://docs.kernel.org/userspace-api/landlock.html) · [systemd execution isolation](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html)

## Phase 9 monitoring boundary

`GET /api/v1/monitoring/metrics` checks current `monitoring:read` permission, granted to administrators, and responds with `Cache-Control: no-store`. Retained traces use the server-generated request UUID, a fixed operation and outcome, duration, and when applicable an allowlisted tool or model family. Prompts, answers, queries, source content, user and ticket identifiers, credentials, and raw errors never enter the collector. Limits and telemetry apply per API process. The Phase 8B worker still shares the API's OS identity and its database grants allow raw retrieval-table reads across departments. OS sandboxing, Linux and hosted CI verification, and real-model adversarial evaluation remain open for Phase 10.

## Phase 8B AI security and governance

The local MCP transport bounds both directions before JSON parsing. It reads in fixed blocks, caps frame length and total incoming session bytes, rejects invalid or incomplete frames, and accepts only JSON-RPC replies from the fixed worker. Worker output is independently validated against authorized database records before use. The inherited environment is restricted, and the API records sanitized transport outcomes using its own database connection.

The worker requires a separate PostgreSQL login. Its allowed identity columns exclude password and refresh-token hashes, it cannot read approval or audit records, and it has no application write grants. Startup rejects elevated roles, role memberships, unexpected data grants, and executable security-definer functions in the application schema. The role still reads raw retrieval tables across departments, so a compromised worker could read rows outside the application's scope. PostgreSQL public temporary-object privileges may still apply.

Windows uses SDK Job Object cleanup and attempts a nested job for memory, CPU, and process-count limits. POSIX uses a separate process group and resource limits for CPU, address space, file size, file descriptors, and core dumps. These controls share the API's OS identity and are not a filesystem or network sandbox. Windows can fall back to parent-only cleanup on hosts that disallow nested jobs. Linux behavior and hosted CI require verification.

AI admission limits requests per authenticated user and concurrent requests per API process. The model prompt bytes, transport, worker, provider, and graph have separate budgets. The Security & Audit interface filters real AI governance, MCP, and approval events for authorized administrators. Canonicalized injection detection covers selected Unicode obfuscation, HTML entities, role delimiters, and tool-call markers. It is heuristic, while authorization and citation checks remain independent of model output.

## Phase 8A write boundary

The approval service uses direct scoped database reads and never invokes the model or MCP while reviewing or executing. The parent API alone signs proposal receipts after investigation evidence is independently verified. The signing keys for bearer credentials, proposal receipts, and decision seals have separate purposes. The browser submits a receipt without supplying editable action parameters. The approval migration guards immutable stored fields and valid transitions. Only the same distinct reviewer who approved a proposal can record its plan, and current scope and permissions are checked again.

The MCP catalog and agent stay read-only. MCP output cannot authorize a write or supply a decision seal. The worker boundaries and remaining host and database trust are documented under Phase 8B above.

## Phase 7C recommendation validation

Resolution proposals require an exact catalog directive and source ID from the currently authorized published material supplied to the model. The response schema rejects unknown actions, command fields, and attempts to override server-controlled proposal fields. The server interprets catalog directives as evidence for review and assigns baseline risk and safeguards. A reviewer still needs to confirm the recommendation applies to the affected system. The existing scope and freshness checks apply before and after generation.

## Phase 7B investigation security

Investigations require IT workspace, document-read, and incident-read permissions from the current session. Each incident tool rechecks the target's department before reading related tickets or resolution history. Published knowledge search applies document and collection scope. The API independently compares typed MCP results with current scoped records before provider use and checks them again after provider output.

The provider receives bounded excerpts as untrusted data. Common injection markers are filtered, and the response schema accepts only known hypothesis categories with exact evidence quotes. Diagnostic suggestions are static review steps. The workflow has no diagnostic command or incident mutation tool. MCP outcome logs and audit events omit ticket text and document content.

## Phase 7A incident authorization

Administrators can access tickets across departments. IT engineers can access and manage their own department's tickets. A ticket assigned to an individual stays visible to that department's authorized IT users. An eligible assignee must be active, in the ticket's department, and hold an administrator or IT engineer role at assignment time.

Ticket search, details, history, and assignee lookup enforce identical department scope. Mutations reject stale versions and invalid transitions and use the authenticated principal as the actor. Authorized ticket history includes resolution text, while the separate security audit stores IDs and operation metadata. Browser rendering treats ticket descriptions and resolutions as plain text.

## Phase 4 retrieval controls

- The authenticated actor's current roles and data scope are checked in SQL before ranking. The query also requires a current published version, an active document, and a completed job for the configured embedding profile. The HNSW evaluation uses the same eligibility conditions. Private grants can be revoked without reindexing.
- Search requests use bounded JSON bodies, a query length limit, the model's real token limit, and a capped Top-K. The API omits vectors from responses and stores no query text. Logs omit query content, source passages, vectors, and authentication material.
- The cached checkpoint uses a verified official ONNX graph and tokenizer. The runtime loads those local data assets and uses the CPU provider. The worker bounds concurrent CPU inference.
- A restore into an isolated cluster precedes an active database switch. Preserve the original PostgreSQL instance and backup. A migration can add embedding tables while leaving the existing administrator, original files, and published chunks intact.

## Phase 3 document controls

| Operation | Employee | IT Engineer | Admin |
| --- | --- | --- | --- |
| List, inspect, and download ready content | Organization, assigned department, or eligible private read grant | Same read access plus owned private content | All documents |
| Create collections and upload | — | Assigned department or owned private scope | All scopes |
| Replace, retry, archive, edit collection | — | Assigned department or owned private scope | All scopes |
| Change document visibility and private grants | — | — | Yes |

Collection access and document access must both match. A private grant adds read access to a document for an active user who can already access its collection. A grant never expands collection membership or management privileges. Archived documents are filtered out of the default list and retain authorized access to version history. Out-of-scope IDs yield the same response as missing resources. These same scope predicates will be required in future retrieval queries.

The upload handler checks authenticated management permission before parsing the multipart body. It enforces a per-file limit, total byte cap, file count, and request deadline. It validates format and content type, checks binary signatures or supported text encodings, and sanitizes names for display and attachment headers. Storage paths are generated from UUIDs under Git-ignored `.local`, outside the Vite and API file-serving roots. Downloads require a ready version and use attachment disposition and `nosniff`.

Parsers run in short-lived processes with a 384 MiB memory limit and a configurable wall-clock timeout. DOCX parsing checks ZIP member paths, count, expanded size, and ratio and reads only required XML parts through defusedxml. PDF processing bounds page count and extraction. Original bytes, document text, and extracted locations are untrusted. The UI renders previews as plain text. Audit records use IDs and action/outcome labels for uploads, publication, failures, retries, permission changes, archival, and relevant denials.

The worker process uses the developer's OS account. Resource limits isolate parser memory and runtime. A production deployment would also need filesystem and network isolation, storage quotas, backup and retention policies, and malware scanning. The original file store and PostgreSQL data should be backed up together.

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

## Phase 6B private MCP boundary

Tool schemas accept queries, result limits, and document or collection identifiers. Identity, permissions, database configuration, and the executable are supplied by the trusted API launcher outside the protocol arguments. The worker accepts only the configured numeric-loopback PostgreSQL connection, uses read-only transactions for tool data access, and writes sanitized audit records separately. Lookup reports metadata for authorized documents. Health reports readiness without hostnames, database details, or credentials.

The fixed tool catalog provides no command, filesystem, arbitrary SQL, or HTTP capability. The worker uses inherited stdio pipes and exposes no listening socket. A local OS user able to inspect or impersonate the parent process is outside this boundary. The launch environment is not an OS sandbox. Request metadata logs and audit rows omit queries, document text, tokens, and tool payloads.

## Phase 6D agent hardening

The workflow API and its private worker both require current IT workspace and document-read permissions. Employee document, search, and Assistant routes retain their own authorization rules. Document and collection scope come from the database. Tool arguments have no identity or permission fields. The graph dispatches the user's explicit read-only action, and retrieved text cannot select a tool.

The parent validates the fixed MCP catalog and accepts structured results up to 32 KiB. It rechecks the bearer session and verifies each returned passage, current version, location, excerpt, and source metadata with the same scope predicates as retrieval. A mismatched result fails the workflow before it reaches the browser or answer provider. Grounded answers filter common injection patterns and validate the model's quoted evidence after inference. Deterministic cases exercise these controls, and robustness against novel instructions in a live model remains unmeasured.

Admission limits are per API process. The SDK closes and reaps the worker on completion, cancellation, timeout, or protocol failure. The 32 KiB application limit applies to structured JSON after the SDK parses stdio. The SDK can buffer an oversized raw line before validation. Transport teardown may add latency beyond the execution deadline. Detailed SDK diagnostics that can contain raw frames are suppressed, with sanitized outcome and request ID recorded by the application.

OS-level sandboxing remains open. The child shares the API process's OS identity. The SDK attempts to use a Windows Job Object for process-tree cleanup. Windows can also enforce resource limits through job configuration. An AppContainer could restrict filesystem and network access, but would need a verified way to reach PostgreSQL and read the application and model cache. On Linux, bubblewrap offers mount and network isolation, with database access and user namespace availability to verify. AppContainer and bubblewrap have yet to be deployed and tested here. [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects) · [Windows AppContainer isolation](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation) · [Linux bubblewrap](https://github.com/containers/bubblewrap/blob/main/README.md)
