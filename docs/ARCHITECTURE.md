# Architecture

## Current workspace flow

```mermaid
flowchart LR
  Browser[Authenticated workspace] --> API[FastAPI permission checks]
  API --> Ingest[Ingestion and indexing workers]
  Ingest --> Evidence[(Published chunks and pgvector)]
  API --> RAG[Scoped retrieval and optional local answer]
  RAG --> Evidence
  API --> Agent[Bounded LangGraph workflow]
  Agent --> MCP[Private stdio MCP]
  MCP --> Scope[PostgreSQL session and row checks]
  Scope --> Evidence
  Scope --> Tickets[(Department-scoped tickets)]
  Agent --> Review[Signed evidence-backed proposal]
  Review --> Approval[Separate administrator decision]
  Approval -->|Record manual plan| Tickets
  API --> Metrics[Sanitized in-memory metrics]
  Metrics -->|Monitoring permission| Browser
```

The browser keeps the shell and health indicator mounted while loading heavier workspace pages on demand. The AI Evaluation page displays the recorded synthetic evidence. Observability displays the current API process window and labels missing measurements. Citation links independently reauthorize their precise source. [Demo walkthrough](SYNTHETIC_DEMO.md) · [Worker security limits](SECURITY.md#phase-10a-worker-authorization)

## Container deployment

```mermaid
flowchart LR
  Client[Browser or TLS gateway] --> Web[Nginx on host loopback]
  Web --> API[FastAPI on private bridge]
  subgraph Shared[Private service network namespace]
    API --> DB[(Loopback PostgreSQL and pgvector)]
    API -->|Private stdio| MCP[MCP worker]
    MCP -->|Scoped database login| DB
    Ingest[Ingestion worker] --> DB
    Embed[Optional embedding worker] --> DB
  end
  DB --> PGData[(PostgreSQL volume)]
  API --> Originals[(Document volume)]
  Ingest --> Originals
  Embed --> Model[Read-only external model cache]
```

Compose mounts individual runtime secrets. Migration and role provisioning are explicit one-shot operations. Hosted CI creates a separate deployment, verifies readiness and MCP, and scans the runtime images. [Deployment and recovery](DEPLOYMENT.md)

## Phase 8A ticket approvals

The authenticated investigation API issues a short-lived, requester-bound receipt for each eligible recommendation. The approval API persists the signed intent and its evidence digests. A distinct administrator reviews the proposal in the Approvals queue. Administrators assigned to a department review there, while unassigned administrators have organization-wide review scope. Engineers can submit and see their own proposals within their department.

Pending proposals can be approved, rejected, or expire. Approved proposals can be recorded, fail validation, or expire. Terminal states have no outgoing transitions. The queue shows elapsed proposals as expired immediately. A later decision, execution attempt, or renewal records that state and its audit event. One live proposal is allowed per requester, ticket version, and recommendation. A fresh receipt can replace a terminal proposal, while replaying its original receipt returns the original result.

The only execution operation adds a reviewed plan record to ticket history and increments the version. The underlying recommendation stays a manual plan. Execution locks the proposal, ticket, and cited document and collection rows. It rechecks the signed decision, requester and reviewer permissions, source digests, catalog risk, ticket version, and expiry before recording the plan and audit event in one transaction. Retries return the stored outcome.

## Phase 7C resolution recommendations

The existing investigation request returns prioritized resolution proposals alongside the ticket record, source evidence, and hypotheses. The API computes eligible proposals from exact `Resolution action: <action>` lines in authorized published knowledge excerpts. Supported identifiers are `refresh_client_session`, `restore_approved_configuration`, and `restore_known_good_release`. Runbook authors add a directive on its own line with the relevant applicability context nearby.

The investigation reuses one generation to select from eligible proposals. The service accepts a selection only when its action, citation, and exact quote match an eligible directive and its category has a cited hypothesis. It rechecks current ticket and document access and content before returning proposals. The server supplies prerequisites, baseline risk, verification, and rollback guidance where applicable. Lower baseline risk comes first. Each proposal carries the incident ID and version for future review.

## Phase 7B read-only investigation

The Incidents page calls `POST /api/v1/agents/run` with action `investigate` and the selected incident ID. The two-step graph issues one MCP batch with incident details, up to three related resolved tickets, recent resolution history, and up to three published knowledge excerpts. The batch has a 45-second transport deadline, including worker startup, within the existing graph deadline. Each worker call retains its 25-second limit. Similarity and knowledge retrieval use PostgreSQL keywords. Related tickets stay within the selected incident's department even for administrators.

The API compares the MCP output with current scoped database results before calling the existing local provider. It verifies the evidence again before returning a generated report. Suggested causes need an exact supporting quote and remain hypotheses. Diagnostic steps come from a fixed list of manual checks. The report links to the authenticated ticket view and exact knowledge chunks.

## Phase 7A incidents and support tickets

The existing Incidents & Tickets route uses the authenticated client to call `/api/v1/incidents`. The service provides paginated exact-ID and PostgreSQL keyword search, scoped details and history, and dedicated assignment, classification, and status endpoints. PostgreSQL generates the ticket number and indexes title and description search. Department and status restrictions are also enforced by the backend.

Tickets move from open to in progress to resolved. Resolving requires a resolution note. Resolved tickets can reopen to in progress or close. Closed tickets are terminal. PostgreSQL row locks and client-supplied versions serialize updates and reject stale mutations. Each change appends a ticket history row and a request-correlated security audit record.

The scoped listing service and repository lookup are available for a future read-only investigation. The agent graph and private MCP tool catalog are unchanged.

## Phase 6D agent security

The API and MCP worker enforce the IT workspace and document-read permissions from current database state. The API verifies returned passages against the authorized published index before displaying them or passing them to the answer provider. The verification reuses the retrieval query's document and collection filters. Graph routing remains fixed to two steps with one worker invocation. [Security boundary and isolation limits](SECURITY.md#phase-6d-agent-hardening)

## Phase 6C workflow execution interface

The existing AI Workflows route keeps its IT workspace navigation gate and sends the selected retrieval or grounded-answer action through the shared authenticated client. A browser request can be cancelled or retried. The result page shows the server's request ID, completed step count, total latency, and reported tool outcomes. Graph and MCP durations can overlap. A pending request shows a waiting state, and failed requests show the API error without inferred tool events.

Successful `POST /api/v1/agents/run` responses contain the recorded MCP and graph tool events. Evidence links reuse the Knowledge Base citation route and reauthorize the selected chunk before displaying the exact span. Workflow results live in page memory, and text is rendered without HTML interpretation.

## Phase 6B private MCP tools

The graph retrieves knowledge through the official Python SDK's stdio client. The API checks the signed bearer token and binds its user and session family to a short-lived child process through private launch configuration. The child rechecks current session and document permissions and executes the existing retrieval and document lookup services. Its catalog contains `knowledge_search`, `document_lookup`, and `service_health`.

One MCP subprocess runs at a time per API process. Each call initializes, verifies discovery, dispatches one typed tool invocation, and closes the worker. The child uses one embedding thread. Search results are limited to five hits and responses to 32 KiB of structured data. The tool deadline is 25 seconds and the client deadline is 30 seconds, plus SDK teardown time within the agent flow. Answer orchestration and local generation remain in the API. The API verifies current access and text spans before supplying MCP passages to the model and revalidates citations after generation.

## Phase 6A read-only agent orchestration

The authenticated `POST /api/v1/agents/run` endpoint executes an in-memory LangGraph state machine. A typed request explicitly chooses `retrieve` or `answer`. The graph runs the route step and one tool step, then ends. Both application steps and graph recursion are bounded. The model cannot select tools. Retrieval uses exact MiniLM search. Answer generation uses the existing Ollama provider at most once and can end without inference when there is no accessible evidence.

The tool boundary validates inputs and rechecks the bearer session and document-read permission from the database. Document and collection scope are enforced by existing queries. An answer revalidates citations against current published sources before returning them. Tool data access uses read-only transactions. Authorization denials use a separate audit transaction.

The graph has a configurable total deadline of 185 seconds by default. A client disconnect cancels the graph and the local provider request. At most four agent database workers are active, each with its own session and a five-second per-statement limit. Cancellation prevents the worker's result from being returned. SQL or local encoding already running may finish before the worker exits. Logs contain request ID, action, outcome, and duration. Graph state stays in memory, and LangSmith tracing is disabled for agent runs.

## Phase 5C assistant and exact citations

The AI Assistant sends one authenticated answer request at a time. Conversation turns stay in memory. The UI displays a pending state until the complete answer arrives, and distinguishes cancellation, timeout, and insufficient evidence. The response includes retrieval, model, and total pipeline timing, plus model load and decode timings when provided by Ollama.

A citation opens the Knowledge Base at its version and requested character range. `GET /api/v1/documents/{document_id}/versions/{version_id}/chunks/{chunk_id}` checks current document and collection access and verifies the version and chunk relationships. The browser renders the returned chunk as text and highlights the cited span.

## Phase 5B grounded answers

`POST /api/v1/answers` requires a valid bearer session with document read permission. It accepts a `question` and optional `collection_id` and `document_id` filters. Exact MiniLM search selects bounded passages from current, accessible published versions. The Ollama provider receives the question and numbered excerpts. It selects verbatim evidence quotes in JSON.

The API checks source numbers and exact character spans, then rechecks the user session, publication status, and permissions. The response contains an extractive answer with document, version, chunk, source locations, and quote offsets. Missing or unverifiable evidence produces an `insufficient_evidence` response. Provider errors and timeouts produce sanitized API errors. Answer generation has no tool hooks or external provider.

## Phase 5A hybrid retrieval

`POST /api/v1/hybrid/search` ranks published chunk text with PostgreSQL full-text search and combines it with the exact MiniLM cosine ranking. `POST /api/v1/keyword/search` uses the full-text channel on its own. Both accept the same query, collection, document, and result-count fields as the semantic endpoint.

Both channel queries check collection and document access, current publication, successful ingestion, and archival before selecting candidates. One chunk or semantic passage represents each version in each channel. Reciprocal rank fusion combines channel ranks by version. Hybrid responses include the contributing ranks and source document, version, chunk, offsets, and locations. Previews and original downloads perform their own authorization checks.

## Phase 4 semantic retrieval

```mermaid
flowchart LR
  Ingestion[Ingestion publishes version] --> Queue[(Embedding jobs)]
  Backfill[Backfill current versions] --> Queue
  Queue -->|Lock and lease| Worker[Embedding worker]
  Chunks[(Published chunks)] --> Worker
  Worker -->|Tokenizer offsets and CPU MiniLM| Vectors[(pgvector passages)]
  Browser[Intelligent Search] --> API[Authenticated search]
  API -->|Local query embedding| Rank[Scope-filtered cosine query]
  Vectors --> Rank
  Rank -->|Passage excerpts and source version| Browser
```

```mermaid
erDiagram
  DOCUMENTS ||--o{ DOCUMENT_VERSIONS : retains
  DOCUMENT_VERSIONS ||--o{ DOCUMENT_CHUNKS : extracts
  DOCUMENT_VERSIONS ||--o{ EMBEDDING_JOBS : indexes
  EMBEDDING_JOBS ||--o{ EMBEDDING_PASSAGES : stages
  DOCUMENT_CHUNKS ||--o{ EMBEDDING_PASSAGES : anchors
```

Revision `20261202_0003` creates `embedding_jobs` and `embedding_passages`. A job is unique per document version, model ID, model revision, and preprocessing version. Composite foreign keys bind each passage to the correct version of both the job and chunk. A passage stores a `vector(384)`, offsets into the unchanged chunk, token count, sequence, and creation time. Job states and attempt counts are separate from ingestion states.

A local worker picks up newly published versions and backfills current versions in bounded batches. ONNX Runtime executes the publisher's pinned MiniLM export on the CPU. The embedding service applies the checkpoint's attention-masked mean pooling and L2 normalization. Existing chunks can yield several token-bounded passages. Each batch extends the job lease. Staged passages become eligible for search when the last batch commits and the job is marked ready. Interrupted jobs are reclaimed. Search checks the active model profile, current document version, archival flag, and both collection and document scopes. The exact query ranks eligible passages with pgvector `<=>` and returns cosine similarity as `1 - distance`.

| Endpoint under `/api/v1` | Behavior |
| --- | --- |
| `POST /semantic/search` | Validate a natural-language query, filter by collection or document, and return up to the configured Top-K authorized passages |
| `GET /semantic/readiness` | Show feature, schema, and pinned local model availability |
| `GET /semantic/stats` | Count accessible current versions by indexing state |
| `GET /documents/{id}/indexing` | Show indexing state, version, attempts, and eligible retry |
| `POST /documents/{id}/indexing/retry` | Requeue a failed job for an authorized manager |
| `POST /semantic/backfill` | Queue a bounded batch of missing current-version jobs for an administrator |

## Phase 3 document ingestion

```mermaid
flowchart LR
    Browser[Knowledge Base] -->|Bearer + bounded multipart| API[FastAPI]
    API -->|Check collection and document scope| PostgreSQL[(PostgreSQL)]
    API -->|Validate, hash, store original| Private[Private UUID storage]
    API -->|Commit version and pending job| PostgreSQL
    PostgreSQL -->|Claim with SKIP LOCKED and lease| Worker[Local worker]
    Private --> Worker
    Worker -->|Read-only parse with time and memory limits| Parser[Format parser process]
    Parser -->|Normalized text, chunks, source locations| Worker
    Worker -->|Publish successful version and audit atomically| PostgreSQL
    PostgreSQL -->|Authorized versions and chunks| API
    Private -->|Authorized attachment| API
```

```mermaid
erDiagram
    USERS ||--o{ DOCUMENT_COLLECTIONS : owns
    DEPARTMENTS o|--o{ DOCUMENT_COLLECTIONS : scopes
    DOCUMENT_COLLECTIONS ||--o{ DOCUMENTS : groups
    USERS ||--o{ DOCUMENTS : owns
    DEPARTMENTS o|--o{ DOCUMENTS : scopes
    DOCUMENTS ||--|{ DOCUMENT_VERSIONS : retains
    DOCUMENTS o|--o| DOCUMENT_VERSIONS : publishes
    USERS ||--o{ DOCUMENT_VERSIONS : uploads
    DOCUMENT_VERSIONS ||--|| INGESTION_JOBS : queues
    DOCUMENT_VERSIONS ||--o{ DOCUMENT_CHUNKS : locates
    DOCUMENTS ||--o{ DOCUMENT_ACCESS_PERMISSIONS : shares
    USERS ||--o{ DOCUMENT_ACCESS_PERMISSIONS : receives
```

Revision `20261202_0002` adds the six document tables. `document_versions` holds the immutable file checksum, uploader, timestamps, and a bounded display preview. `documents.current_version_id` references a version of that specific document through a composite foreign key. Each version has one persisted job. A chunk has a deterministic UUID derived from its version UUID and position. The `(version_id, position)` constraint prevents duplicate positions and JSONB stores source offsets and references. Private read grants use `(document_id, user_id)` as a composite key.

Uploads stream through filename, size, MIME, and signature checks. SHA-256 detects duplicates within the collection and matching visibility scope, with owner isolation for private documents. The collection row lock serializes duplicate checks and replacements. The API writes originals before committing metadata so a committed version can be processed. Definite rollbacks clean up newly written files. A worker sweep checks aged unreferenced UUID blobs under an advisory lock and handles cases where a process crashed before commit.

Jobs progress from `pending/queued` to `processing/extracting`, `processing/publishing`, and `ready/complete` or `failed`. The worker claims a pending or expired-lease job using `FOR UPDATE SKIP LOCKED`. Publication checks the lease token and writes chunks, preview, job outcome, audit event, and the new current-version pointer in one transaction. A failed replacement keeps the previous published version. The higher successful version number wins when processing finishes out of order.

### Phase 3 HTTP surface

All paths below are under `/api/v1`. Collection, document, version, and chunk lists are paginated.

| Path | Methods and behavior |
| --- | --- |
| `/collections`, `/collections/{id}` | List, create, edit collection name and description |
| `/documents`, `/documents/{id}` | List by title or filename and filters, upload multipart batch, and read details |
| `/documents/limits`, `/documents/stats` | Read actual limits and access-filtered overview statistics |
| `/documents/{id}/versions` | List history and upload one replacement |
| `/documents/{id}/versions/{version}/status` | Read persisted stage, outcome, attempts, and safe error code |
| `/documents/{id}/versions/{version}/preview`, `.../chunks`, `.../download` | Read normalized text, ordered sources, or original attachment once the version is ready |
| `/documents/{id}/versions/{version}/retry` | Requeue a failed job within the attempt limit |
| `/documents/{id}/permissions` | Read and update visibility and explicit private read grants |
| `/documents/{id}/archive` | Archive and retain history |

## Phase 2 identity and persistence

The FastAPI factory creates a PostgreSQL connection pool when a database URL is configured. A request-scoped session releases its connection at the end of the request and rolls back unfinished work. Identity mutations commit the state change and its audit event together. Database conflicts and connectivity failures use the existing error envelope. `/health` reports process liveness and `/ready` uses `SELECT 1` to check database connectivity. Alembic owns schema changes.

```mermaid
erDiagram
    DEPARTMENTS o|--o{ USERS : groups
    USERS ||--o{ USER_ROLES : holds
    ROLES ||--o{ USER_ROLES : grants
    USERS ||--o{ REFRESH_SESSIONS : opens
    USERS o|--o{ AUDIT_EVENTS : acts
    DEPARTMENTS {
      uuid id PK
      string name
      timestamptz created_at
    }
    USERS {
      uuid id PK
      string email UK
      string display_name
      string password_hash
      bool is_active
      uuid department_id FK
      timestamptz created_at
    }
    ROLES {
      string code PK
      string name UK
    }
    USER_ROLES {
      uuid user_id PK,FK
      string role_code PK,FK
      timestamptz assigned_at
    }
    REFRESH_SESSIONS {
      uuid id PK
      uuid user_id FK
      uuid family_id
      string token_hash UK
      timestamptz created_at
      timestamptz expires_at
      timestamptz revoked_at
      timestamptz rotated_at
    }
    AUDIT_EVENTS {
      uuid id PK
      uuid actor_id FK
      uuid target_id
      string action
      string outcome
      uuid request_id
      timestamptz created_at
    }
```

Migration `20261202_0001` seeds the three role definitions. A composite key prevents duplicate role assignments. Departments have a case-insensitive name index. The refresh-session family index and partial unique index keep one current token per family. The audit index supports chronological pages. An audit target is a generic resource ID, while `actor_id` references a user when one is known. The department foreign key prepares later document authorization against the caller's server-loaded department.

### Authentication and permissions

1. Login normalizes the email, applies process-local rate limits, and verifies an Argon2id hash. The API sets an opaque HttpOnly refresh cookie and returns a signed, short-lived JWT and the current profile.
2. Protected requests send a Bearer JWT. The API verifies its signature, claims, session family, account status, and current role membership. Administrative mutations serialize through a transaction-scoped advisory lock before changes that could affect the active administrator count.
3. Refresh locks the user and token row, invalidates the prior digest, and issues a new random token with the original family expiry. A rotated token used again revokes the family. Logout and account deactivation revoke server-side session state.
4. The React provider holds the access token in memory and posts a refresh on reload. The routing guard, sidebar, and page search consume the server-provided permission set. The API remains the authorization boundary.

| Capability | Employee | IT Engineer | Admin |
| --- | --- | --- | --- |
| Own profile, shared workspace, settings | Yes | Yes | Yes |
| IT workflow, incident, and approval previews | — | Yes | Yes |
| Administration previews | — | — | Yes |
| User, status, and role changes | — | — | Yes |
| Department directory and changes | — | — | Yes |
| Security audit retrieval | — | — | Yes |

### HTTP surface

| Prefix | Routes |
| --- | --- |
| Operations | `GET /health`, `GET /ready` |
| `/api/v1/auth` | `POST /login`, `POST /refresh`, `POST /logout`, `GET /me` |
| `/api/v1/users` | `GET /`, `POST /`, `PATCH /{user_id}`, `PATCH /{user_id}/status`, `PUT /{user_id}/roles` |
| `/api/v1/roles` | `GET` |
| `/api/v1/departments` | `GET`, `POST`, `PATCH /{department_id}` |
| `/api/v1/audit-logs` | `GET` |

Collection routes accept bounded `limit` and `offset`. The user directory also supports `q`. Missing credentials and invalid sessions return 401, denied permissions return 403, conflicting updates return 409, and invalid input returns 422. The frontend adds `/login`, `/profile`, and `/departments` and connects the existing user and audit routes to the API.

## Phase 1 application shell

```mermaid
flowchart TD
    Preferences[PreferencesProvider] --> Router[React Router data router]
    Router --> Shell[AppShell and HealthProvider]
    Shell --> Navigation[Sidebar, drawer, topbar, and page search]
    Shell --> Outlet[Route outlet with child error boundary]
    Outlet --> Pages[Overview, Assistant, Knowledge Base, Settings, and previews]
    Shell -->|Existing API client| Health[FastAPI GET /health]
```

- `app/modules.ts` supplies route paths, names, groups, icons, and descriptions to the router, navigation, breadcrumbs, overview links, and search. Unknown URLs offer a link to Overview. Errors inside a route render a local fallback, keeping the shell available. A static production host needs an `index.html` fallback for browser-history routes.
- `app/shell` owns navigation and layout. `features` owns page behavior and domain layouts. `components` holds shared panels, headings, notices, empty states, icon buttons, hints, and the modal. Page search indexes only the static route metadata and supports arrow keys and Enter.
- `HealthProvider` scopes the liveness request to the application shell. The topbar and Overview render the same validated result, including the live version in Overview. Navigation does not start another health check. Overview can recheck on demand, and leaving the shell cancels outstanding work.
- `PreferencesProvider` parses a versioned local-storage record and keeps only theme, sidebar, and motion preferences. It applies the theme and reduced-motion state to the root document. If storage is unavailable, controls still work for the current session.

### Design system and accessibility

| Element | Implementation |
| --- | --- |
| Palette | The theme tokens in `frontend/src/styles.css` define deep navy navigation `#0F172A`, blue actions `#2563EB`, teal accent `#0D9488`, the light canvas `#F8FAFC`, white surfaces, and secondary copy `#64748B`. Dark mode overrides surface, text, border, and status tokens. |
| Typography and icons | Locally served Inter with Segoe UI and system fallbacks. Lucide icons accompany text or an accessible name. |
| Responsive layout | The desktop navigation collapses to an icon rail. Smaller screens use a native modal drawer. Container queries adapt content to the available area, including after the rail collapses. |
| Keyboard and screen readers | A skip link, current links, breadcrumbs, visible focus, and route-change focus establish a navigation sequence. Native dialogs handle modal focus and background inertness. The search combobox keeps focus on the input and announces its active option. Tooltips show on hover or focus, while controls carry their own accessible names. |
| Motion | The interface responds to both the system's `prefers-reduced-motion` setting and the local reduced-motion preference. |

## Phase 0 runtime

```mermaid
flowchart LR
    Vite[Vite dev server] -->|Serves the React app| Browser
    Browser -->|GET /health| API[Uvicorn and FastAPI]
    API -->|Typed JSON and request ID| Browser
    Settings[Validated settings] --> API
    API --> Logs[JSON application logs]
```

1. Vite serves the frontend at `http://127.0.0.1:5173`. React mounts the health feature and initiates one logical check. React Strict Mode can replay the effect during development, so cleanup aborts the superseded request.
2. The central API client sends a credential-free request to `GET /health`, checks both the HTTP status and the runtime JSON shape, and cancels the request on cleanup or after five seconds.
3. FastAPI validates settings at startup. CORS allows browser reads from the configured origins. The health route returns `status`, `service`, and `version` and marks the response `no-store`.
4. The request middleware generates a request ID and emits a JSON log with the HTTP method, route template, status, and elapsed time. API error handlers return `code`, `message`, and `request_id`. The middleware sanitizes unexpected errors before response headers are sent. CORS preflight responses are generated by the outer CORS middleware.

The frontend checks on mount and on demand. A connected result reflects a successful request at the time of the check. The health endpoint reports process liveness. Future readiness checks can reflect required infrastructure such as the database.

## Repository boundaries

| Area | Responsibility |
| --- | --- |
| `frontend/src/app` | Route registry, router, and shell |
| `frontend/src/components` | Shared interface primitives |
| `frontend/src/features` | Route pages, health request lifecycle, and preferences |
| `frontend/src/lib` | Shared browser-side API client |
| `backend/nexusrag/main.py` | App assembly, CORS, request correlation, exception boundary |
| `backend/nexusrag/api` | HTTP routes and error handling |
| `backend/nexusrag/config` | Validated settings and structured logging |
| `backend/nexusrag/schemas` | Public response shapes |
| `tests/backend` | API contract and middleware tests |
| `scripts` | Repeatable local integration checks |
| `infrastructure` | Deployment configuration as infrastructure is introduced |

Future business routes use `/api/v1`. Add `services`, `models`, `repositories`, and `security` packages as the first features need their responsibilities. The intended data path is route → service → repository → PostgreSQL. Authentication and authorization apply at the API and service boundaries, with repository queries scoped to the caller's allowed data.
