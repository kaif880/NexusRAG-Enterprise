# Project status

**Phase 11B release verification · 4 December 2026**

The Knowledge Base ingests PDF, DOCX, TXT, CSV, and Markdown. It supports collection and document management, version history, source previews, authorized downloads, controlled retries, and archival. Overview uses document statistics scoped to the signed-in user. The Phase 2 identity baseline, including the administrator initializer fix, is committed locally as `d45e5db`.

## Phase 11B release audit

Started from `8f4f4e3`. The release workflow adds authenticated MCP smoke coverage in the built Linux stack and a checksum-verified image vulnerability gate. The full local regression results remain **121 backend passed, one skipped, and 53 frontend passed**. Hosted results are tied to each published commit. [GitHub Actions](https://github.com/kaif880/NexusRAG-Enterprise/actions)

The first hosted run exposed a clean-checkout fixture dependency and fixable image vulnerabilities. The corrected run passed all six jobs, including **113 Linux backend tests with nine model-dependent skips**, both frontend jobs, Windows backend, secret scanning, and Linux deployment. All three runtime images passed the fixed high and critical vulnerability gate. The deployment job verified migrations, proxy readiness, and authenticated MCP with POSIX resource limits in an isolated runner. [Verified hosted run](https://github.com/kaif880/NexusRAG-Enterprise/actions/runs/47310523411)

## Phase 11A deployment readiness

Started from `360e08a`. The Windows backend ran the complete suite against a fresh, memory-capped Linux PostgreSQL container on a random loopback port. **121 passed and one opt-in Gemma test skipped** in **291.54 s**. Tests exercised database authorization, real MCP transport and worker cleanup, citation checks, approval replay and concurrency, and sanitized telemetry. Local **53 frontend tests**, lint, typecheck, build, and smoke passed.

Verified Compose configuration for all profiles and bootstrapped PostgreSQL **17.12** with **pgvector 0.8.7** in the disposable Linux test container. The bootstrap created the expected application role without superuser, role-creation, or database-creation privileges. Secret-file loading and CI YAML and shell syntax passed. The pinned full-stack image build was deferred at the local memory preflight. Linux application startup and hosted Actions are prepared and remain unexecuted.

OSV reported zero findings across **85 pinned Python packages**. npm reported zero findings across **301 dependencies**, and `pip check` passed. The deployment pins use the patched Node and Nginx releases reviewed during this phase. OS-package image scanning, full worker OS sandboxing, reranking, and guarded real-model evaluation remain open. [Deployment procedures and verification limits](DEPLOYMENT.md)

## Phase 10C UI, performance, and documentation polish

Started from `062c5f1`. Fixed long search-title overflow, debounced title filters, and scheduled Knowledge Base polling after in-flight reads finish. Approval read failures offer retry. Observability follows the existing panel layout, and AI Evaluation distinguishes recorded synthetic results from missing measurements. Removed obsolete Overview and evaluation placeholders.

Chrome checked all 14 workspace pages, login, and the missing-page route at **1440, 768, 390, and 320 px** with synthetic API fixtures. No page-wide overflow remained, including the long-title search result. The mobile navigation opened and dismissed with Escape, and Ctrl+K focused page search. **39 focused frontend tests** passed, along with lint, typecheck, production build, live smoke, and API readiness.

Seven routes defer their code until opened. The production entry script decreased from **437.26 to 372.03 kB** and from **130.28 to 115.88 kB gzip**. This measures entry bytes. Opening deferred routes downloads their chunks. The four-keystroke title-filter test produced one search-filter request after the initial load. Full regression and Linux CI remain reserved for Phase 11. The walkthrough reuses the previously verified synthetic fixtures. [Synthetic demo](SYNTHETIC_DEMO.md) · [Evaluation and remaining measurements](PHASE10B_EVALUATION.md)

## Phase 10B final integration and AI evaluation

Started from `fcb035e`. The full backend run recorded **117 passed, four failed, and one skipped**. The six-test targeted rerun passed, including all four initial failures. All **48 frontend tests** passed with lint, typecheck, build, API readiness, and smoke. The deterministic RAG evaluation passed **7/7** cases, including **2/2** validated citations, **5/5** expected abstentions, and **2/2** blocked prompt-injection cases. Real MCP and cached MiniLM exercised agent authorization and grounding.

Gemma was skipped because the host had **804.6 MiB available** at the idle preflight, below the existing **1,024 MiB** threshold. Cold and warm inference, real-model scores, and human-reviewed scores remain unavailable. No compatible reranker was cached, so the previous matched comparison continues to support Semantic Search as the default. Linux and hosted CI verification remain pending. [Consolidated evaluation and commands](PHASE10B_EVALUATION.md)

## Phase 10A enterprise security hardening

Started from `d5159b8`. PostgreSQL enforces MCP visibility from a verified live session and current role and department. The dedicated login no longer reads raw authentication sessions, credential columns, approval or audit data, or unrelated versions and jobs. Direct SQL tests verified organization access, cross-department exclusion, mismatched session denial, role-switch denial, and failure when row security is disabled. Real MCP investigation verified incident and published document scope, evidence revocation, and sanitized telemetry. The cached MiniLM agent regression rejected malicious and stale tool output using a deterministic answer provider.

Verified the earlier protected archive and created and inspected a fresh checksummed custom backup before atomically applying `20261204_0008` and enrolling the existing role on port 55433. The active worker returned zero unbound documents, incidents, or users. Real MCP handshake, API restart with scoped login verification, readiness, frontend, and CORS smoke passed.

**37 focused backend tests passed** across the Windows verification runs. The checks covered session replay, RBAC, upload bounds and path traversal, document permissions and citations, worker lifecycle and malformed replies, approval races and rollback, and telemetry privacy. No Gemma inference ran.

Windows verified the Python file, socket, and process access checks. These checks and the existing process resource controls leave native code, external OS networking, and same-user access outside their boundary. Windows AppContainer and Linux UID and namespace isolation were evaluated and remain unverified deployment work. Real LLM adversarial evaluation and hosted CI remain open. [Security boundaries](SECURITY.md#phase-10a-worker-authorization)

## Phase 9 lightweight LLMOps and observability

Started from `951a26b`. The Observability page uses the administrator-only metrics endpoint for request outcomes, nearest-rank p50 and p95 latency, timeouts, resource-limit outcomes, provider-reported tokens, and recent correlated traces. Coverage includes search, retrieval, the grounded-answer API, model generation, agent requests, MCP tools, investigations, and approval execution. The in-memory window defaults to one hour and 4,096 events per API process. Cost, memory, and unreported token counts are unavailable.

Restarted only the Windows development API, verified the dedicated MCP login against the configured PostgreSQL database on port 55433, and passed API, frontend, and CORS smoke checks. The existing frontend and workers kept their process IDs. The monitoring UI passed **35 frontend route tests**, lint, typecheck, and a production build.

The focused backend verification passed **22 tests** across the initial run and final rerun of the two integration checks. The tests verified one authenticated investigation with four real MCP tool outcomes, keyword retrieval, and concurrent and replayed approval calls. The monitoring endpoint correlated them to their request IDs, denied unauthorized readers, and excluded source and ticket content. Investigation synthesis was deterministic, and token handling was verified with mocked Ollama replies.

The worker's shared OS identity and cross-department SQL read access remain Phase 10 risks. Linux, hosted CI, and real Gemma telemetry verification remain open. [Security boundaries](SECURITY.md#phase-9-monitoring-boundary) · [Runtime setup](../infrastructure/README.md#provision-the-mcp-login)

## Phase 8B AI security and governance

Started from `5cc8c54`. The fixed local MCP peer now has byte limits before JSON parsing in both directions, server-side validation of returned evidence, a restricted environment, and a separate read-only PostgreSQL login. The API provides per-user and per-process request budgets, a prompt-size budget, and generation and investigation policy switches. Security & Audit can filter persisted AI, MCP, and approval events using the existing administrator permission. Common obfuscated instruction and tool-call markers are screened before generation.

The Windows backend runs passed **38 tests** across real MCP, investigation, governance, malicious peers, worker cleanup, and PostgreSQL approval regressions. The investigation returned two verified sources in **12.71 s** using a deterministic completion. A separate authenticated retrieval and authorization test used the cached MiniLM model through real MCP and a deterministic answer provider. The approval checks covered separation of duties, immutable parameters, replay and concurrent execution, expiry, evidence revocation, and rollback on audit failure. All **34 frontend route tests** passed, along with lint, typecheck, and the production build. The running development services passed the HTTP and CORS smoke check.

Provisioned and verified the restricted login on local development port 55433 at revision `20261203_0007`. Its credential was added to ignored local configuration. The new worker configuration takes effect at the next API start.

The Windows tool reported the nested Job Object active. The process still shares the API's OS identity, and the restricted login still has raw read access to retrieval tables across departments. Filesystem and network sandboxing, Linux and hosted CI verification, and real LLM adversarial evaluation remain open. [Security boundaries](SECURITY.md#phase-8b-ai-security-and-governance) · [Worker configuration](../infrastructure/README.md#provision-the-mcp-login)

## Phase 8A human approvals

Started from `d4f8d69`. The investigation API supplies signed, expiring receipts. The Approvals queue supports separate submission, review, rejection, and explicit recording of an approved plan. The only ticket write records the plan in history and advances the ticket version. Distinct people, current scope, evidence, risk, version, and expiry are checked before recording.

The focused backend suite passed **18 tests**, including the two migration revisions and empty-schema downgrade and upgrade, populated downgrade protection, immutable parameters, authorization and separation, replay and concurrency, expiry, stale versions, source revocation, and real-MCP receipt submission. Chrome reviewed an API-submitted synthetic proposal, approved it, recorded the plan, and opened the ticket history at 390 px. One history record was written and the ticket stayed open. The local health and CORS smoke check passed.

A separate fault-injection test verified that an audit-write failure leaves the proposal approved, the ticket version unchanged, and no partial history record. Retrying recorded the plan successfully. All **37 frontend tests** passed, with lint, typecheck, and the production build.

Port 55433 advanced through `20261203_0006` to `20261203_0007`. The previous protected archives and new pre-migration custom backups were checked before application. The resulting approval tables, partial intent index, and pgvector installation were verified.

The MCP tool catalog remains read-only. The approval path validates signed artifacts against current records without calling the worker. Phase 8B separately hardened the local worker boundary. [Approval security](SECURITY.md#phase-8a-write-boundary)

## Phase 7C evidence-backed resolution recommendations

Started from `de8db72`. The existing investigation report shows proposed actions separately from verified records and hypotheses. Proposals identify their source and carry priority, baseline risk, prerequisites, verification steps, and rollback guidance where applicable. The workflow reuses one generation and abstains unless the selection matches an exact directive in currently authorized published evidence and has a cited hypothesis. The response carries the ticket ID and version for future human review.

The focused Windows backend run passed **16 tests**, covering a grounded proposal through real MCP, no evidence, forged citations and quotes, unknown actions and command overrides, permission changes during generation, and existing graph behavior. The database-backed test also verified no ticket version change. The **32 frontend route tests** covered proposal rendering and abstention. Investigation synthesis used a deterministic provider.

The current catalog covers three manual action types and requires explicit runbook directives. Real LLM recommendation quality, human approval integration, Linux, and hosted CI remain open. [Recommendation architecture](ARCHITECTURE.md#phase-7c-resolution-recommendations)

## Phase 7B read-only incident investigation

Started from `48ccf46`. The incident interface requests a bounded LangGraph investigation. One private stdio MCP worker gathers the target, same-department resolved tickets, their recent resolution notes, and authorized published keyword matches. The API validates current scope and evidence before and after model generation. Reports show quoted evidence, labeled hypotheses, and manual checks. The provider performs at most one generation.

Before applying revision `20261203_0005` on port 55433, verified the prior protected archive checksum and catalogs, then created and verified a fresh protected custom-format dump. The new revision, GIN search index, and pgvector were verified. Against the configured database, readiness, a fresh synthetic login, authorized queue search, and ticket history passed. The synthetic account and ticket were rolled back.

The focused backend run passed **15 tests**, covering real MCP authorization, exclusion of restricted documents and resolutions, permission revocation during generation, insufficient evidence, and existing worker cleanup and graph regressions. All **36 frontend tests** passed, along with ESLint, TypeScript, and the production build. Investigation synthesis used a deterministic provider. Live LLM quality, Linux and hosted CI verification, and assisted mutations remain open. [Investigation architecture](ARCHITECTURE.md#phase-7b-read-only-investigation)

Chrome ran the investigation through the authenticated API and real MCP in **8.70 s** with one synthetic historical resolution and one deterministic provider call. It rendered the hypothesis separately from the evidence, opened the linked historical ticket, and passed the 390 px viewport check and local health and CORS smoke. A slower cold worker triggered the original transport timeout during verification. The investigation batch now has a bounded 45-second budget.

## Phase 7A incident management foundation

Started from `472e281`. Incidents & Tickets supports authenticated creation, unique ticket IDs, scoped search and filtering, assignment, classification, status changes, and resolution history. Ticket writes and their security audit records are atomic. Administrators have organization-wide access and IT engineers have access within their current department. The application exposes read-only service and repository methods for future investigation.

Chrome verified sign-in, incident creation, exact ticket ID search, assignment, two status transitions, and visible resolution history against the isolated API and PostgreSQL database. The 390 px viewport and local health and CORS smoke check passed.

Five focused PostgreSQL tests passed, including migration metadata parity, retention of an existing record through an empty-ticket downgrade, rejection of a populated-ticket downgrade, lifecycle history, and role and department denial. Of two concurrent writes using the same version, one succeeded and one received HTTP 409. Five deterministic agent routing and execution regression tests also passed during the phase.

The focused frontend suite passed **35 tests**. ESLint, TypeScript, and the production build passed.

Phase 7A completed with disposable migration verification. Phase 7B applied additive revision `20261203_0005` to the configured development database. [Incident architecture](ARCHITECTURE.md#phase-7a-incidents-and-support-tickets)

## Phase 6D agent security and evaluation

Started from the clean Phase 6C checkpoint `723acae`. The workflow API now enforces the UI's IT workspace permission in addition to document-read permission. It verifies each MCP search hit against the currently authorized index and fails closed when a passage, version, excerpt, or source locator disagrees. Catalog and response validation reject mismatched schemas, unexpected content, and oversized structured replies. Logs retain request IDs and sanitized outcomes.

On five synthetic requests using real stdio, disposable PostgreSQL, and cached MiniLM, all five searches completed. The final run recorded **7.70–19.17 s** end to end and **7.49–19.03 s** in MCP, including worker startup and teardown. The engineer received no match for the Finance-only document and the administrator retrieved it. The API rejected five forged or out-of-scope result sets and a result whose document access was revoked. The deterministic answer provider produced a validated quote on authorized evidence and was skipped for the indirect-injection sample.

The final agent and MCP suite passed **14 tests**. The regression reproduced a Windows worker that outlived LangGraph cancellation and verified the fix with process exit and slot reuse. The cancelled call took **3.86 s** from start to teardown. An **8 s** deadline returned after **8.53 s** including teardown. All four malformed-peer cases failed closed, and the process inventory showed **zero remaining MCP workers**. Eight focused grounded-answer regression tests passed earlier in the phase.

All **29 frontend route tests** passed, along with ESLint, TypeScript and the production build. The local API and frontend smoke check passed.

Real LLM behavior, Linux and hosted CI verification, and OS-level isolation remain open. Limits apply per API process and the SDK parses the stdio frame before the application enforces its response-size limit. [Reproduction steps](LEARNING_GUIDE.md#phase-6d-exercise) · [Security boundary](SECURITY.md#phase-6d-agent-hardening)

## Phase 6C agent execution interface

Phase 6B was secret-scanned and checkpointed locally as `a30b035`. AI Workflows now submits authenticated retrieval and grounded-answer requests while preserving the existing workspace access gate. Completed results show the server's tool outcomes, duration, request ID, and citations. Pending, cancelled, timed out, and failed requests show their status without inferred progress.

In Chrome, an authenticated synthetic retrieval completed through LangGraph and the private MCP worker in **7.60 seconds** across two graph steps. The UI displayed the real `knowledge_search` and `retrieve` outcomes and opened the exact authorized citation. A 390-pixel viewport check and isolated HTTP smoke passed. The browser run used cached MiniLM with Gemma disabled. Grounded-answer rendering was exercised with a deterministic frontend response. Linux and hosted CI verification remain pending. [Workflow architecture](ARCHITECTURE.md#phase-6c-workflow-execution-interface)

**29 frontend route tests passed**, including cancellation, timeout, retry, and grounded-answer rendering with an exact citation. ESLint, TypeScript, and the production build passed. The earlier **6-test backend agent run** included authenticated MCP execution on disposable PostgreSQL. On resumption, the **5 deterministic backend agent tests** passed again. The browser and database-backed MCP checks were reused from the completed verification.

## Phase 6B secure local MCP

Phase 6A was secret-scanned and checkpointed locally as `eb943d1`. The official MCP Python SDK `2.3.0` runs a private stdio worker for knowledge search, document metadata, and sanitized health. The authenticated graph invokes retrieval through that worker. The launcher binds verified session identifiers outside the tool messages. The worker rechecks active sessions and document permissions and records sanitized outcomes for dispatched tools.

**15 focused tests passed** against disposable PostgreSQL databases. Tests exercised real stdio initialization, tool discovery, metadata and health execution, invalid arguments including a spoofed identity, forbidden document access, timeout, and worker startup failure. The authenticated graph retrieved through MCP with the cached MiniLM model. Its answer regression used a deterministic provider. The real protocol test took **11.51 seconds** and the multi-request authenticated graph regression took **46.13 seconds**, including subprocess startup and teardown. These are test durations. The worker is limited to one subprocess per API process, one embedding thread, five search hits, and 32 KiB per structured response. Peak memory was not measured. Linux and hosted CI verification remain pending. [MCP security boundary](SECURITY.md#phase-6b-private-mcp-boundary)

## Phase 6A read-only agent orchestration

Phase 6A builds on published Phase 5 checkpoint `fd15e7c`. LangGraph `1.2.25` and its required dependencies resolved with the existing application pins on Windows Python 3.13. `POST /api/v1/agents/run` invokes one explicitly selected, permission-checked tool for exact retrieval or grounded answers. The graph enforces two steps, a deadline, and disconnect cancellation, and logs only request metadata. Answer runs reuse the existing local provider and citation checks.

**21 focused tests passed** for deterministic routing, tracing suppression, termination, cancellation, fail-closed errors, authorization, and RAG regression. PostgreSQL integrations used disposable databases and the cached real MiniLM encoder. The agent answer test used a deterministic provider. Isolated HTTP health, readiness, smoke, OpenAPI, and anonymous denial passed. No real Ollama agent run was performed. Linux and hosted CI verification and the Phase 5D benchmarks remain outstanding. [API behavior and limits](ARCHITECTURE.md#phase-6a-read-only-agent-orchestration)

## Phase 5D retrieval and RAG evaluation

Phase 5C is checkpointed locally as `b6f3127` after secret scans. A matched retrieval run on one disposable pgvector database compared all three modes on 32 queries. Recall@1 was **96% semantic**, **84% hybrid**, and **80% keyword**, with zero labeled forbidden hits across modes. Semantic remains the default. The deterministic answer harness passed **7 of 7** cases and **15 targeted tests** passed, including authorization and citation regressions. Cross-encoder reranking remains disabled pending approved weights and a CPU measurement. [Evaluation and reproducibility](RAG_EVALUATION_PHASE5D.md)

The initial Gemma trial was interrupted by the memory guard. Both retries stopped at preflight for insufficient available memory, including after the approved application-only pause. The application restarted and passed smoke. Phase 5D cold and warm timings and real-model quality scores remain pending. Development and rollback PostgreSQL revisions and the protected backup checksums were reverified. Linux disposable PostgreSQL and MiniLM verification, hosted workflow execution, and Linux memory sampling remain outstanding.

## Phase 5C assistant and citation experience

The verified Phase 5B baseline is committed locally as `1352504`. The existing AI Assistant now submits authenticated questions and displays a conversation in page memory. It supports cancellation, retry, timeout, and insufficient-evidence states. Responses arrive as complete answers. Citations open the exact version and highlight the returned quote after an independent access check.

Chrome asked one synthetic account-recovery question using Gemma 3 4B on the local Ollama runtime. It displayed one grounded citation and opened the matching highlight in the Knowledge Base. The page stayed within a 390-pixel viewport, and the browser check found no conversation content in local storage. Server timings were **1.52 s retrieval**, **70.83 s model wall time**, and **76.06 s total answer pipeline**. Ollama reported **47.03 s load** and **7.23 s decode** within the model stage. Model loading was the largest contributor. The development profile uses a 1,024-token context and unloads after each request to limit memory pressure. A bounded warm keep-alive is configurable for hosts with more available memory.

Gemma is enabled in the ignored development configuration and runs on numeric loopback port `11435` with cloud access disabled. Managed startup, live route checks, and smoke passed after reloading the development application. **11 targeted backend tests** and **39 frontend tests** passed, along with ESLint, TypeScript, and the production build. The browser check used a disposable database and the active and rollback database configurations stayed in place.

## Phase 5B grounded answers

The authenticated `POST /api/v1/answers` endpoint uses exact MiniLM retrieval and an opt-in loopback-only Ollama provider. It validates each quotation and rechecks source access and the user session before returning citations. The checked-in defaults leave answer generation off. Phase 5B verification reused the cached Gemma 3 4B model on `D:`, with a 1,024-token context and a 150-second timeout on this 8 GiB host.

**12 targeted backend tests passed.** Mocked provider tests covered local-only routing, deadlines, citation rejection, excluded passages, prompt injection filtering, and permission changes during inference. A separate real Ollama test generated an answer to a synthetic account-recovery question, verified the quote and its document and version references, and took 134.22 seconds end to end. Pip dependency validation passed. Live readiness, OpenAPI, and the smoke script passed against the isolated Phase 5B API and the existing frontend. [Local setup](../README.md#grounded-answers-api)

## Phase 5A hybrid retrieval

The Phase 4 baseline is committed locally as `df25d26`, and the verified Phase 5A checkpoint is `a18a18c`. Phase 5A adds PostgreSQL full-text search, reciprocal rank fusion with exact MiniLM search, and Keyword and Hybrid choices in Intelligent Search. The saved exact semantic result ranked first more often, so Semantic remains the default. Search preserves collection and document permissions, current version checks, and version-specific source links. A separate cross-encoder model was deferred.

The targeted backend run passed **11 tests**, including Alembic upgrade, downgrade and metadata parity, keyword coverage, published versions, and collection and document permissions. All **36 frontend tests**, ESLint, TypeScript, and the production build passed. Managed startup and smoke passed on isolated API and frontend ports `18082` and `15175`. Keyword and hybrid returned zero forbidden or inactive sources on the 32-query fixture. [Measured results](RETRIEVAL_EVALUATION.md#phase-5a-keyword-and-hybrid-results--3-december-2026)

The active database on `55433` advanced to `20261203_0004` after the original backup checksum and a fresh protected pre-migration dump were verified. The GIN index is valid and the document chunk fingerprint stayed identical. An authenticated hybrid paraphrase against the live database returned the expected published version at rank one and opened its preview. Verification rows were rolled back. The rollback database on `55432` was preserved.

## Phase 4 implementation and verification

The Phase 3 baseline is committed locally as `d45d7bf`. The baseline rerun passed 51 backend tests and 34 frontend tests. ESLint, TypeScript, and the production build passed. `ticket.pdf` retained the safe diagnostic `ocr_required`. The diagnostic was verified using job metadata alone.

The original development database on `127.0.0.1:55432` remains on revision `20261202_0002`, with one active administrator. A consistent `pg_dump` archive is stored in an ACL-restricted directory under `.local`. A restore drill into a separate PostgreSQL 17.12 instance on port `55434` matched the revision, administrator count, and all 13 table counts and fingerprints. Read-only verification also found the original tables matched the archive snapshot.

After Docker storage moved to `D:\DockerData`, the official `pgvector/pgvector:0.8.7-pg17-bookworm` image replaced the stopped RAM-backed scratch instance on `55433`. The new service uses a dedicated persistent volume and a 384 MiB cap within the engine's 1.917 GiB allocation. The bootstrap ran through local peer authentication with no credential or backup mounts. The custom archive restored successfully into PostgreSQL 17.12. All 13 table counts and fingerprints matched. The restricted application role verified pgvector 0.8.7 and its cosine operator over loopback. Existing Docker volumes were checked through read-only metadata.

Phase 4 adds the pinned MiniLM CPU model, tokenizer-aware passages, the leased embedding worker, additive vector schema `20261202_0003`, authenticated search, indexing status and retry, and a 32-query synthetic evaluation. Python 3.13.18 on Windows verified PyTorch and Sentence Transformers compatibility. A cold PyTorch request exceeded four minutes during integration, so the app uses the same pinned checkpoint's official ONNX export for CPU inference. **57 backend tests** passed on Windows, including real vectors, migration and rollback, recovery, and exact and HNSW authorization. **36 frontend tests**, ESLint, TypeScript, and the production build passed. Managed Windows startup, status, smoke check, and shutdown passed on API port `18081` and frontend port `15174`.

The evaluation measured 96% Recall@1, 100% Recall@3 and Recall@5, and MRR@5 of 0.98 in both modes. Exact warm retrieval took 15.649 ms median and 21.372 ms p95. The restored database advanced to `20261202_0003`. The owner's existing IT policy returned at rank 1 for a paraphrased account-recovery query, with similarity 0.4417 and 34.10 ms warm retrieval. The check read the published version and kept private excerpts out of output. [Phase 4 architecture](ARCHITECTURE.md#phase-4-semantic-retrieval) · [Evaluation results](RETRIEVAL_EVALUATION.md)

Chrome uploaded a synthetic account recovery policy, observed ingestion and indexing readiness, ran natural-language search, and opened its authorized source version. Overview displayed live indexing counts. The mobile employee run excluded the synthetic private document. The browser reported no unexpected console errors. Captures are under `.local/screenshots/phase-4/` as `desktop-indexed-document.png`, `desktop-semantic-search.png`, `desktop-authorized-source.png`, and `mobile-authorized-results.png`.

The first Chrome attempt measured authenticated resource reads that exceeded the previous five-second timeout. Workspace requests now have a 20-second default and the health check keeps its five-second limit. The final check passed using the host's ONNX runtime and the isolated pgvector database.

### Phase 4 database reconciliation · 3 December 2026

The restored database on port `55433` remains at `20261202_0003` with pgvector `0.8.7`. No application services were running during reconciliation. Transaction-scoped table locks prevented writes during verification and reconciliation. All ten shared domain tables, effective permissions, and all ten original audit rows matched. The restored-only `embedding_ready` event matched the successful indexing job and was preserved.

The restored database retained all six refresh-session rows, revoked the one remaining unrevoked row, and recorded an audit event. No sessions were copied from the original. Rollback-scoped API checks verified fresh login, refresh rotation, and rejection of revoked cookies and access tokens.

After owner approval, the final parity check passed with locks held on both databases and on the launcher. The local configuration switched to port `55433` with embeddings enabled. An in-process API check against the configured database verified readiness, fresh login, restored document access and original download, and rank-one semantic retrieval of the expected published version. A synthetic upload passed parsing, publication, indexing, and rank-one retrieval. The test account, rows, and temporary storage were rolled back or removed. Managed startup and status, live `/ready`, and the API and frontend smoke check passed. The original database, its backup, and the protected previous configuration remain available. [Rollback procedure](../infrastructure/README.md#roll-back-this-workspaces-phase-4-cutover)

## Phase 3 verification

| Check | Actual result |
| --- | --- |
| Database and migration | Applied additive revision `20261202_0002` to the existing development database on PostgreSQL `17.12`, port `55432`. The existing user and role records, including the active administrator, were preserved. An isolated migration test verified upgrade, downgrade to Phase 2, re-upgrade, and Alembic metadata parity. |
| Backend | **51 tests passed**, including **18 PostgreSQL integration cases** in disposable databases. The suite checks extraction and source locations, upload limits and validation, duplicate handling, version publication, retry and recovery, scoped access, and previous identity behavior. `pip check` passed. |
| Frontend | **34 tests passed** across five files. ESLint, TypeScript, and the Vite production build passed. |
| Browser | Desktop and mobile Chrome exercised signed-in access, collection creation, batch and drag-and-drop upload, processing to Ready, text and source chunks, failed replacement and retry, archival, private visibility, and employee read-only filtering. No unexpected console errors were recorded. |
| PowerShell | Managed startup, status, repeated startup, smoke check, and shutdown passed on API port `18080` and frontend port `15173` using isolated data. PostgreSQL on `55432` was reused and stayed running. The already-running default services were left running. |

### Ingestion examples

| Synthetic file | Stored result |
| --- | --- |
| `quartz.pdf` | Ready. “Quartz brief” is located on page 1, paragraph 1. |
| `charter.docx` | Ready. “Keep café notes current.” is located under “Team charter”, paragraph 2. |
| `cafe.txt` | Ready. “Café operations notes.” is located on line 1, paragraph 1. |
| `queue.csv` | Ready. `Operations \| ready` is located on row 2, line 2. |
| `launch.md` | Ready. The “Launch checklist” heading and first paragraph retain lines 1 and 3. |
| `incomplete.pdf` | Failed after two attempts. The previous `quartz.pdf` version remained published. |

Browser captures are in Git-ignored `.local/screenshots/phase-3/` as `desktop-ingested-documents.png`, `desktop-source-chunks.png`, `desktop-failed-replacement.png`, and `mobile-authorized-documents.png`.

The [architecture diagrams and API table](ARCHITECTURE.md), [document authorization matrix](SECURITY.md), and [interview learning guide](LEARNING_GUIDE.md) describe the implementation. Scanned PDFs require OCR before extraction. Document title and filename search is available in Knowledge Base. Docker daemon and pgvector runtime verification remain pending.

## Phase 2 database and migration verification

| Check | Actual result |
| --- | --- |
| Windows environment | Python `3.13.18`, pip `26.3`, Node `22.19.0`. Docker CLI `29.10.1` and Compose `v5.8.1` responded. The Docker service was stopped and its daemon pipe unavailable. Initial inspection found no local PostgreSQL service, executables, or application database variables. |
| PostgreSQL fallback | Verified and extracted a portable PostgreSQL `17.12` distribution inside `.local/postgres17`. Started a new SCRAM-authenticated cluster at `127.0.0.1:55432`. No system install was needed. |
| Compose and pgvector | `docker compose -f infrastructure/compose.yaml config --quiet` passed with the existing Docker client configuration permission warning. The Compose image includes pgvector. The portable verification server confirmed the extension was unavailable, and container runtime verification remains pending. |
| Migration correctness | Applied revision `20261202_0001` to scratch databases and ran `upgrade head → downgrade base → upgrade head` with Alembic. Verified role seeding, empty schema after downgrade apart from Alembic's version table, and `command.check` against the ORM metadata. |
| Local development data | Applied the Phase 2 migration on the dedicated local development database. Generated settings are in ignored `backend/.env`. The project owner then created the administrator interactively. |
| Test isolation | Integration tests created UUID-named scratch databases via the local maintenance connection and removed only the databases they created. Browser verification used separate fresh databases with distinct owner roles. |

## Phase 2 application verification

| Check | Actual result |
| --- | --- |
| Backend | `.venv\Scripts\python.exe -m pytest -p no:cacheprovider` ran **25 tests** against the portable cluster, including 12 isolated PostgreSQL cases. Coverage includes readiness, migrations, Argon2id, valid and invalid login, JWT and session expiry, session rotation and replay, logout, disabled accounts, authorization and escalation, concurrent last-admin protection, origin checks, rate limiting, and audit correlation. |
| Frontend | `npm.cmd test` ran **31 tests**. `npm.cmd run lint`, `npm.cmd run typecheck`, and `npm.cmd run build` passed. |
| Browser | Chrome `158.0.8127.107` on real FastAPI and PostgreSQL verified guest redirect and original-route return, admin sign-in, HttpOnly refresh rotation on reload, user and department writes, role changes, deactivate/reactivate, audit entries, logout, IT Engineer navigation, direct admin-route denial, and the revoked-session state. The flow exercised desktop and mobile views. |
| Developer inspection | `pip check` passed. Git ignores generated and secret paths, including `.local`, `.venv`, `backend/.env`, `frontend/node_modules`, and `frontend/dist`. |

The browser harness used generated credentials and ran the interactive initializer path with test input against its separate database. Captures are under `.local/screenshots/phase-2/`. Expected 401 responses occurred during guest restoration and revocation. Chrome recorded no unexpected console errors.

### Administrator initializer follow-up

The configured PostgreSQL 17.12 server responded on loopback port `55432` and matched Alembic head `20261202_0001` in a read-only check. The old initializer's broad error handler hid a `UnicodeEncodeError` when Windows hidden password input returned a supplementary character as two UTF-16 code units. It used the same message for rejected account fields. The initializer now decodes the console password before validation and prints separate input, configuration, and database diagnostics with fixed text.

The new PostgreSQL regression reproduced the original message on a scratch database before the fix. After the fix, it verified the missing-migration diagnostic, successful initialization and sign-in with the same Unicode character, Argon2id storage, the audit event, and the second-admin guard. All 33 backend tests passed using disposable PostgreSQL databases for the integration tests.

## Phase 2 file inventory

- Database and migrations under `backend/alembic.ini`, `backend/migrations/`, `backend/nexusrag/models/`, and `backend/nexusrag/repositories/`. The pinned backend dependencies are in `backend/requirements.txt`.
- Backend identity under `backend/nexusrag/{api,schemas,security,services}/`, with the app factory, interactive `cli.py`, shared `errors.py`, and typed settings updated or added in the same package.
- Browser identity under `frontend/src/features/{auth,identity}/`. Updated the router, shell navigation and search, overview links, shared API client, and style imports.
- Added `infrastructure/compose.yaml`, PostgreSQL and identity tests in `tests/backend/`, and session-flow tests beside the frontend provider. Updated `pyproject.toml` and the existing route regression tests.
- Updated `README.md`, `AGENTS.md`, `infrastructure/README.md`, the database configuration example, and `docs/{PROJECT_STATUS,ARCHITECTURE,ROADMAP,DECISIONS,SECURITY,LEARNING_GUIDE}.md`.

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

- The health endpoint checks the FastAPI process. `/ready` checks database connectivity. Apply Alembic migrations separately before signing in.
- The UI checks on initial load and on explicit refresh or retry. Interactive Swagger UI uses a public CDN for its assets, while the OpenAPI JSON is local.
- The repository defines Windows and Linux GitHub Actions jobs. Verification ran on the local Windows host. Hosted workflow execution remains pending because the repository has stayed local.
- Global search indexes authorized page names and descriptions. Knowledge Base supports metadata search. Semantic retrieval, AI responses, ticket operations, approval execution, and telemetry require future services.
- Hosted production needs an SPA fallback for deep links. Browser checks used local Chrome and targeted keyboard and accessibility tree checks.
