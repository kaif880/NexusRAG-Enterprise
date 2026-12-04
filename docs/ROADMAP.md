# Roadmap

NexusRAG Enterprise is a portfolio project for Capgemini 2027 computer science campus recruitment. Each phase produces a runnable slice with evidence that its critical path works.

| Phase | Scope | Exit evidence |
| --- | --- | --- |
| 0 · Foundation | Monorepo, typed configuration, FastAPI, React, live health UI, tests, CI definition, and documentation | Both local servers run, a browser reads the real health endpoint, and tests and build run successfully |
| 1 · Application shell | Responsive navigation, accessible keyboard page search, design tokens and themes, live API status, application routes, and honest module previews | Browser verifies desktop, tablet, and mobile layouts, keyboard navigation, preference persistence, and API connection recovery |
| 2 · Identity and data | PostgreSQL and Alembic, pgvector-ready Compose, Argon2id login, rotating sessions, RBAC, user and department management, and audit | A real disposable PostgreSQL database upgrades and downgrades, authorization tests cover allowed and denied requests, and the browser executes real identity workflows |
| 3 · Knowledge ingestion | Scoped uploads, format parsers, retained versions, deterministic chunks, access-controlled previews, and recoverable ingestion jobs | Supported files create traceable chunks and failed replacements preserve published versions |
| 4 · Semantic retrieval | Local MiniLM embeddings, token-aware passages, pgvector cosine ranking, scoped search, and labeled retrieval evaluation | A paraphrased query retrieves authorized current sources and exact and HNSW quality are measured on synthetic data |
| 5A · Hybrid retrieval | PostgreSQL full-text search, reciprocal rank fusion with MiniLM, and authorized source previews | Keyword and hybrid metrics on the existing fixture, plus authorization and publication regression checks |
| 5B · Grounded answers | Authenticated local answer API, validated citations, evidence abstention, prompt injection safeguards, and bounded inference | A locally generated answer cites approved published chunks and fails closed on invalid or inaccessible evidence |
| 5C · AI Assistant and citations | Authenticated question submission, in-memory conversations, cancellation, latency breakdown, and exact citation links | A real browser question using the local model opens the cited authorized version and highlights the quoted span |
| 5D · RAG evaluation and performance | Matched retrieval comparison, rubric-based RAG regression, and bounded local cold and warm inference | Saved quality, authorization, latency, and memory measurements with the retrieval decision |
| 6A · Read-only agent orchestration | LangGraph routing and termination, authorized retrieval and grounded answers, execution deadlines and cancellation | Focused workflow and authorization tests and an authenticated API with request-correlated events |
| 6B · Secure local MCP | Private stdio server, read-only tool allowlist, trusted session binding, and audit | The authenticated graph retrieves authorized sources through real MCP |
| 6C · Agent execution interface | Authenticated read-only workflow UI, completed execution events, cancellation, and exact citations | A browser retrieves authorized evidence through the graph and MCP and opens its cited passage |
| 6D · Agent security and evaluation | API and tool authorization, verification of MCP results, bounded worker lifecycle, and synthetic evaluation | Scoped access, spoofed requests, malformed responses, and worker teardown are exercised with recorded outcomes |
| 7A · Incident management foundation | PostgreSQL incidents and support tickets, scoped queue, assignment, lifecycle, and resolution history | A browser creates and resolves a ticket while the API excludes cross-department access and records changes |
| 7B · Read-only incident investigation | Scoped MCP evidence retrieval, bounded investigation reports, and linked incident and document evidence | A browser opens a report with verifiable evidence, labeled hypotheses, and manual diagnostic suggestions |
| 7C · Evidence-backed resolution recommendations | Prioritized, typed proposals with runbook citations, prerequisites, risk, verification, and rollback guidance | Grounded proposals are displayed separately from hypotheses and unsupported selections are discarded |
| 8A · Human-in-the-loop approvals | Signed incident proposals, separate requester and reviewer, and explicit ticket-history recording | A reviewer approves and records a proposal while stale, unauthorized, and duplicate operations fail closed |
| 8B · AI security and governance | Bounded MCP stdio, restricted worker grants, request and resource budgets, and categorized audit events | Malformed peers, excessive privileges, policy denials, and approval regressions are exercised |
| 9 · Lightweight LLMOps and observability | Bounded process-local operation metrics, model usage, and request-correlated monitoring | Authenticated requests and real MCP tools produce sanitized traces under administrator-only access |
| 10A · Enterprise security hardening | PostgreSQL worker row policies, reduced grants, Python I/O restrictions, and OS isolation assessment | Direct worker reads respect current identity and scope, and focused adversarial regressions exercise existing controls |
| 10B · Final integration and AI evaluation | Complete local regression suites, synthetic RAG and agent scoring, and guarded optional model evaluation | Consolidated report records measured results, model gates, and skipped verification |
| 10C · UI, performance, and documentation polish | Responsive layout fixes, accessible recovery states, deferred route loading, and a synthetic walkthrough | Browser widths, focused regressions, production bundle sizes, and demo commands are recorded |
| 11A · Deployment readiness and final regression | Reproducible Linux containers, migration and backup procedures, hosted CI, and dependency review | Record local and hosted verification separately, including resource or platform blockers |
| 11B · Release audit and publication | History hygiene, release documentation, Linux deployment smoke, and image scanning | Verify the published SHA and report Actions outcomes for that commit |

Phases 6A through 6D cover the read-only workflow foundation. Phase 7A supplies the ticket lifecycle and Phase 7B adds read-only investigation. Phase 5D real-model evaluation, reranking measurements, and hosted verification remain open.

Security runs through each phase. Authorization starts with the data model and applies to retrieval, citations, ticket actions, and administration. Prompt isolation and least-privilege tools become acceptance criteria when those features are introduced.
