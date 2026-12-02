# Roadmap

NexusRAG Enterprise is a portfolio project for Capgemini 2027 computer science campus recruitment. Each phase produces a runnable slice with evidence that its critical path works.

| Phase | Scope | Exit evidence |
| --- | --- | --- |
| 0 · Foundation | Monorepo, typed configuration, FastAPI, React, live health UI, tests, CI definition, and documentation | Both local servers run, a browser reads the real health endpoint, and tests and build run successfully |
| 1 · Application shell | Responsive navigation, accessible keyboard page search, design tokens and themes, live API status, application routes, and honest module previews | Browser verifies desktop, tablet, and mobile layouts, keyboard navigation, preference persistence, and API connection recovery |
| 2 · Identity and data | PostgreSQL and Alembic, pgvector-ready Compose, Argon2id login, rotating sessions, RBAC, user and department management, and audit | A real disposable PostgreSQL database upgrades and downgrades, authorization tests cover allowed and denied requests, and the browser executes real identity workflows |
| 3 · Knowledge ingestion | Scoped uploads, format parsers, retained versions, deterministic chunks, access-controlled previews, and recoverable ingestion jobs | Supported files create traceable chunks and failed replacements preserve published versions |
| 4 · Retrieval and answers | Embeddings, PostgreSQL keyword search, vector similarity, hybrid ranking, cross-encoder reranking, cited answers, and conflict detection | Retrieval quality is measured on a labeled set and citations resolve to the relevant source versions |
| 5 · IT operations | LangChain and LangGraph orchestration, allowlisted MCP tools, incident investigation, ticket workflows, and human approval | An investigation produces evidence and a proposed action, with mutation gated by an authorized approval and audit record |
| 6 · Evaluation and administration | Prompt injection defenses and evaluations, observability, costs, and administration dashboard | Evaluation records include citation quality, authorization failures, prompt injection handling, latency, and cost |

Security runs through each phase. Authorization starts with the data model and applies to retrieval, citations, ticket actions, and administration. Prompt isolation and least-privilege tools become acceptance criteria when those features are introduced.
