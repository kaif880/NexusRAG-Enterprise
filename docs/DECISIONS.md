# Architecture decisions

## Phase 11A deployment boundary

Keep a separate deployment Compose project and retain the existing database-only development file. The application container reads individually mounted secret files. PostgreSQL listens on numeric loopback in a private project namespace shared with the Python services so MCP can retain its verified loopback database binding. Serve the built frontend and API behind one published loopback port. Run migrations and privileged role provisioning explicitly. Keep the model cache outside the images.

## Phase 10A database worker authorization

Keep private stdio MCP while binding the dedicated login to current session scope in PostgreSQL. Use an enrolled login, a narrowly projected worker identity, and security-definer row predicates with a fixed search path. Application pool roles retain their existing access. Refuse to downgrade while worker logins are enrolled so a rollback does not silently reopen raw reads. Keep Python I/O restrictions as defense in depth and track native process isolation separately.

## Phase 9 process-local observability

Keep a bounded in-memory window in the API process. Use the existing request UUID for HTTP and operation traces, and expose an administrator-only typed snapshot. Use nearest-rank percentiles over retained samples. Keep the event schema restricted to operation, outcome, timing, allowlisted tool and model family, and numeric provider usage. No monitoring service, database tables, or model calls are needed to serve metrics. A deployment with multiple API processes gets a separate window per process.

## Phase 8B MCP and governance boundaries

Keep the SDK sessions and tool contracts while enforcing frame and session bounds in the local stdio transport. Fail closed without a configured restricted worker login. Move tool outcome auditing to the parent so the worker does not need audit writes. Reuse the existing audit API with category filtering. Keep policy admission and resource limits local to each API process.

## Phase 8A approval execution

Limit Phase 8A execution to a ticket history record. Sign the intent and decision separately in the API, and bind them to the actor, evidence, version, expiry, and exact server catalog template. Use the existing identity advisory lock, proposal and ticket locks, and locks on cited documents and collections. Commit the history record, resulting version, terminal state, and audit event together. This keeps execution idempotent without introducing a background worker or an MCP write surface.

## Phase 7C proposal boundary

Use typed, proposal-only catalog actions. Accept exact directives from authorized published knowledge and require a matching cited hypothesis. Historical resolutions may support a hypothesis. The model selects from eligible actions using the existing generation call, and the service supplies the steps and risk. The response is a review artifact with an incident ID and version. Human approval and execution remain outside this phase.

## Phase 7B evidence-based investigation

Route investigations by a selected incident ID. Run four fixed read tools in one request-owned MCP worker under the shared deadline. Use same-department resolved tickets and published keyword search to collect evidence without loading MiniLM for this workflow. The API independently re-runs the scoped source queries before using the tool output and again after generation.

Use the existing local provider for at most one generation. Constrain it to cause categories and exact quotes from supplied evidence. Build diagnostic suggestions from predefined manual checks. The report separates current ticket records and retrieved evidence from possible causes, and can return retrieved evidence when the local provider is disabled.

## Phase 7A incident lifecycle

Use one department-scoped queue for incidents and support requests. PostgreSQL generates a shared unique sequence number and the public ticket ID includes the type prefix. Internal API URLs use immutable UUIDs. A ticket keeps its department and type throughout the lifecycle.

The backend authorizes against the caller's current identity and department. Ticket mutations take the existing identity lock before locking the ticket row. Version checks reject stale updates. Persist lifecycle history and the corresponding metadata-only audit event in the same transaction. Downgrade can remove an empty incident schema and fails if tickets exist.

## Phase 6D agent trust boundary

Require both IT workspace and document-read permissions before launching a workflow and whenever the worker accesses data. Bind identity from the verified bearer session. Reauthorize the parent before it uses retrieval results, and compare each passage and its metadata against the scoped current index using the requested document and collection filters. Reject the entire result if any entry fails verification. The answer path retains its published-source and citation rechecks after inference.

Validate the discovered MCP catalog, structured response and result limits, and keep SDK diagnostics that may include raw frames out of application logs. Keep the MCP exchange in a separately cancellable task so LangGraph's native cancellation cannot interrupt SDK teardown. The HTTP request waits for cleanup even if the graph stops waiting for its node. The process runs under the API's OS identity with its database connection settings. OS-level separation and deployment-specific resource caps remain open. [Agent security boundary](SECURITY.md#phase-6d-agent-hardening)

## Phase 6A bounded local graph

Use LangGraph's state graph with an explicit route and one read-only tool invocation. Pin the graph package and its runtime closure. Reuse the existing provider and verification logic, with tracing and persistence disabled. Give cancelled workers their own database sessions and a database statement deadline so request cancellation does not share or strand a request-owned session.

## Phase 5D evaluation and retrieval default

Retain exact MiniLM retrieval as the default based on the matched version-level comparison. Keep keyword search available without the model and hybrid search selectable. Defer cross-encoder reranking until an approved local model trial measures a quality improvement and its latency and memory costs.

Separate fixture-driven pipeline assertions from real model results and human review. Use disposable databases and one isolated local Ollama inference slot for the performance pilot. Record cold or resident state, stage timings, and sampled process memory. Preserve the development model's unload settings and its connection configuration.

## Phase 5C assistant and source navigation

Use the existing authenticated API client and retain the conversation in component memory. One request is active per assistant page. A cancellation aborts the browser request, and the API closes its provider request when it observes the disconnect. Answers and source text render as plain text. An exact citation link contains only version and chunk identifiers and character offsets. The Knowledge Base independently authorizes the chunk and marks the Unicode character range.

Report retrieval, model wall time, and total answer pipeline time separately. Preserve native Ollama load and decode times when present. Keep the model unload default on the 8 GiB development host. A bounded keep-alive option permits a warm model on hosts with enough available memory.

## Phase 5B grounded answers

Use an opt-in provider interface with a loopback-only Ollama adapter. Validate an installed GGUF model before supplying authorized excerpts. Disable proxies and redirects, use bounded input and output, enforce an inference deadline, and allow one local inference at a time per application process. The application has no model download or tool execution path.

Use exact MiniLM retrieval for answer context. Separate instructions from user questions and excerpts, filter common instruction-injection patterns, and require structured selections of short verbatim quotes. Construct the answer and citations from verified document spans. Recheck the session, publication, and permissions before returning cited text. This keeps the answer extractive and provides an explicit insufficient-evidence response when it cannot be verified.

## Phase 5A full-text and hybrid retrieval

Use PostgreSQL English full-text search over existing published chunks and a GIN expression index. Search terms use PostgreSQL lexemes joined with OR, with cover-density ranking for keyword matches. Retrieve one best chunk or passage per version in each channel and fuse ranks with `1 / (60 + rank)`. Each channel contributes up to four times the requested result count, with a floor of 20 candidates. Both channels run in one SQL statement and apply collection, document, publication, archival, and request filters before ranking. Prefer the semantic source where both channels find the same version.

Keep exact semantic search available on its existing API. Keyword search works independently of the model. Reuse the cached MiniLM encoder for the hybrid channel. Cross-encoder reranking requires a separate model and is deferred. The GIN index is an additive migration. The full-text expression also works on the Phase 4 schema while the development and rollback databases retain their revisions.

## Phase 4 local embedding and exact retrieval

Use the revision-pinned all-MiniLM-L6-v2 checkpoint. A reference check ran with Python 3.13.18, PyTorch `2.15.0+cpu`, Sentence Transformers `6.3.0`, and Transformers `5.25.0`. A cold PyTorch API process exceeded four minutes on the Windows host during integration. The application uses the publisher's pinned CPU ONNX export and applies the checkpoint's mean pooling and L2 normalization. Cache the graph and tokenizer under `.local` and verify their hashes. Track model and preprocessing identity so reindexing can create a new job profile while preserving existing versions and chunks.

Use a separate leased worker and exact, scope-filtered cosine retrieval for the initial corpus. Compare HNSW in a disposable database with the same model and filtering rules. Evaluate relevance and measurements at representative corpus sizes before enabling an index in the application database. [Evaluation methodology](RETRIEVAL_EVALUATION.md)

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

## 006 · Route metadata drives navigation

Use React Router's data router so every module has a stable URL and a route-level error boundary. Derive the sidebar, breadcrumbs, overview links, and keyboard page search from one registry. This keeps route labels and availability aligned as the app grows.

## 007 · Theme and navigation preferences stay in the browser

Use CSS custom properties for palette, spacing, and state colors. Store only validated theme, sidebar, and motion preferences in a versioned local-storage entry. Native dialogs provide modal focus and Escape behavior without a second component library. Serve Inter and Lucide with the application so the shell can render without a font or icon CDN.

## 008 · Previews disclose service availability

Expose module URLs now so navigation and layout can be reviewed independently of backend development. Mark previews visibly, use meaningful empty states, and disable operations that require a missing service. Keep the assistant's draft in page memory and share the real FastAPI liveness result between the topbar and Overview.

## 009 · PostgreSQL owns identity integrity

Use SQLAlchemy sessions over psycopg and version the PostgreSQL schema with Alembic. Foreign keys and unique indexes enforce membership and session integrity in the database. Keep the pgvector-enabled Compose image and introduce the extension migration when a later schema needs vector columns. Separate liveness from database readiness so operators can distinguish a running API from a usable connection.

## 010 · Server-side session families with a memory-only access token

Use a five-minute access JWT and a rotating opaque refresh cookie with a seven-day absolute default lifetime. Hash refresh tokens before storage, revoke a family on reuse, and check current account, roles, and session state for Bearer requests. This gives logout and account deactivation immediate server-side effect for subsequent requests.

## 011 · Serialize administrator changes

Take the same PostgreSQL advisory transaction lock for administrator API writes and interactive bootstrap. Check current privileges after acquiring it and refuse a role or status change that would leave zero active administrators. Write the audit event in the mutation transaction.

## 012 · PostgreSQL as the ingestion queue

Keep one persisted job per version and run a separate local worker. Transactional claims with expiring leases recover interrupted work. Finalization verifies the lease token and publishes a replacement only after it is ready. The schema uses standard PostgreSQL and leaves vector indexing to retrieval work.

## 013 · Private originals, version-linked text

Store original bytes under generated UUID filenames outside the served tree. Keep normalized chunks, preview text, source locations, and SHA-256 in PostgreSQL. Retain earlier versions and use archival for removal from the active view. Separating content from filenames prevents path input from deciding storage location.

## 014 · Collection and document access intersect

Require scope checks on both parent collection and document for all content reads. Use scoped department or owner write access for engineers. Keep explicit read grants and visibility changes under administrator control.
