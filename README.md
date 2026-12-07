# NexusRAG Enterprise

**Permission-aware enterprise knowledge retrieval, grounded AI answers, and human-reviewed IT incident workflows.**

[![CI](https://github.com/kaif880/NexusRAG-Enterprise/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kaif880/NexusRAG-Enterprise/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB)
![TypeScript](https://img.shields.io/badge/TypeScript-React-3178C6)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)

NexusRAG helps teams find authorized institutional knowledge, verify the sources behind AI-generated answers, and investigate IT incidents without giving an AI agent unrestricted write access. It combines retrieval-augmented generation (RAG), database-enforced access control, and an evidence-backed human approval workflow.

[Screenshots](#application-gallery) · [Architecture](docs/ARCHITECTURE.md) · [Setup](SETUP.md) · [Demo walkthrough](docs/SYNTHETIC_DEMO.md) · [Verification](docs/PROJECT_STATUS.md) · [Security](docs/SECURITY.md)

## Core workflows

| Capability | Implementation |
| --- | --- |
| Knowledge management | PDF, DOCX, TXT, CSV and Markdown ingestion, versioning, scoped collections and source previews |
| Intelligent search | MiniLM semantic search, PostgreSQL full-text search and hybrid reciprocal rank fusion |
| Grounded AI answers | Optional local Ollama inference, validated source quotations and insufficient-evidence abstention |
| Agentic investigation | Bounded LangGraph workflows and private, read-only MCP tools |
| Incident management | Department-scoped tickets, assignment, lifecycle and resolution history |
| Human approval | Signed evidence-backed proposals, separate reviewer and audited manual-plan recording |
| Identity and governance | JWT, rotating sessions, RBAC, PostgreSQL row policies and audit records |
| Observability | Sanitized request-correlated traces, latency and outcome metrics |

## Application gallery

Captured in Chrome against a running NexusRAG instance with an isolated PostgreSQL database and synthetic IT operations data. The assistant and investigations used a deterministic demo provider. The browser opened the assistant citation and verified the exact highlighted passage. Observability shows requests measured during this demo. Select any image to view it at full resolution.

### Overview dashboard

[![Workspace overview with backend readiness, document indexing totals, and module navigation](docs/screenshots/overview.webp)](docs/screenshots/overview.webp)

| Knowledge Base | Intelligent Search |
| --- | --- |
| [![Published support documents with collection filters and processing status](docs/screenshots/knowledge-base.webp)](docs/screenshots/knowledge-base.webp) | [![Semantic search with ranked passages, similarity scores, and source previews](docs/screenshots/intelligent-search.webp)](docs/screenshots/intelligent-search.webp) |
| **AI Assistant** | **Incidents & Tickets** |
| [![Grounded account recovery answer with a verified citation to the exact source location](docs/screenshots/ai-assistant.webp)](docs/screenshots/ai-assistant.webp) | [![IT incident queue with severity filters and a gateway connectivity ticket open](docs/screenshots/incidents-tickets.webp)](docs/screenshots/incidents-tickets.webp) |
| **Human Approvals** | **Observability Dashboard** |
| [![Approval queue with a pending manual plan, runbook evidence, and reviewer actions](docs/screenshots/human-approvals.webp)](docs/screenshots/human-approvals.webp) | [![Operation counts, latency percentiles, and sanitized request traces from the demo](docs/screenshots/observability.webp)](docs/screenshots/observability.webp) |

## Architecture

```mermaid
flowchart TD
    UI[React workspace] --> API[FastAPI and authorization]
    API --> ING[Ingestion and embedding workers]
    ING --> DB[(PostgreSQL and pgvector)]
    API --> RAG[Scoped retrieval]
    RAG --> DB
    RAG --> LLM[Optional local Ollama]
    LLM --> VERIFY[Citation validation]
    API --> AGENT[LangGraph investigation]
    AGENT --> MCP[Read-only MCP tools]
    MCP --> DB
    AGENT --> REVIEW[Separate human reviewer]
    REVIEW -->|Record approved manual plan| API
    API --> METRICS[Sanitized telemetry]
```

The API enforces access before retrieval and revalidates citations against current authorized data. MCP has a separately scoped database login; it cannot execute incident mutations. Human approval records a manual plan rather than executing infrastructure commands.

See the [detailed architecture and trust boundaries](docs/ARCHITECTURE.md).

## Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| Backend | Python 3.13, FastAPI, SQLAlchemy, Alembic |
| Data and retrieval | PostgreSQL 17, pgvector, full-text search, MiniLM ONNX |
| AI orchestration | LangGraph, MCP SDK, optional Ollama |
| Deployment | Docker Compose, Nginx |
| Quality | Pytest, Vitest, ESLint, TypeScript, GitHub Actions |

## Verification and limitations

| Evidence | Recorded result |
| --- | --- |
| Full local backend regression | 121 passed, 1 optional Gemma test skipped |
| Full local frontend regression | 53 passed |
| Phase 11B hosted CI | All six jobs passed |
| Deterministic RAG evaluation | 7/7 cases passed |
| Deployment verification | Linux startup, migration, proxy readiness and authenticated MCP smoke |
| Security gates | Git history secret scan and fixed high/critical runtime image vulnerability gate passed |

[Verified Phase 11B Actions run](https://github.com/kaif880/NexusRAG-Enterprise/actions/runs/47311015468) · [Current CI](https://github.com/kaif880/NexusRAG-Enterprise/actions) · [Evaluation details](docs/PHASE10B_EVALUATION.md)

These are recorded results, not a guarantee of production readiness. Real-model quality and latency batches, human-reviewed evaluation, reranking measurements and full worker OS isolation remain open. Metrics are process-local. Local Ollama generation is optional and requires sufficient memory.

## Quick start

Clone the repository:

```bash
git clone https://github.com/kaif880/NexusRAG-Enterprise.git
cd NexusRAG-Enterprise
```

Choose a setup path:

- **Docker:** Follow [full-stack deployment](docs/DEPLOYMENT.md#install-and-start) for the Linux containers, database migration, initial administrator and application startup. The documented default frontend is on port 8080.
- **Windows development:** Follow [local setup](SETUP.md#run-on-windows-powershell) for Python 3.13, Node.js 22 LTS, PostgreSQL 17 with pgvector, environment configuration and the PowerShell launcher.

The local development frontend is on port 5173 and the API on port 8000. Initialize an administrator rather than using a shared default password. Enable the optional model features only after preparing their caches. Keep secrets and private data out of Git.

## Run on Windows PowerShell

See the [complete Windows development guide](SETUP.md#run-on-windows-powershell), which includes the following steps.

### Start PostgreSQL on a fresh Compose volume
[Fresh database setup](SETUP.md#start-postgresql-on-a-fresh-compose-volume).

### Resume this workspace's pgvector database
[Existing development database procedure](SETUP.md#resume-this-workspaces-pgvector-database).

### Migrate and initialize the administrator
[Migration and administrator setup](SETUP.md#migrate-and-initialize-the-administrator).

### Start, inspect, and stop the workspace
[Service commands and local endpoints](SETUP.md#start-inspect-and-stop-the-workspace).

## Enable local semantic search

[Model cache and embedding worker setup](SETUP.md#enable-local-semantic-search).

## Hybrid retrieval

[Hybrid search configuration and benchmark](SETUP.md#hybrid-retrieval).

## Grounded answers API

Authenticated `POST /api/v1/answers` returns a grounded answer with validated citations or abstains if evidence is insufficient. [Provider and API setup](SETUP.md#grounded-answers-api).

## Read-only agent API

Authenticated `POST /api/v1/agents/run` supports retrieval, answers and incident investigation. [Agent setup and permissions](SETUP.md#read-only-agent-api).

### Incidents & Tickets

[Incident workflow and approval setup](SETUP.md#incidents--tickets).

## Repository structure

| Path | Purpose |
| --- | --- |
| `backend/` | FastAPI, database models, retrieval, security and workers |
| `frontend/` | React workspace and frontend tests |
| `tests/backend/` | Backend and integration tests |
| `infrastructure/` | Compose, deployment and database provisioning |
| `scripts/` | Development, smoke and evaluation utilities |
| `docs/` | Architecture, security, evaluation and operations |

## Local checks

[Complete commands and disposable database requirements](SETUP.md#local-checks).

## Documentation

- [Setup and operations](SETUP.md)
- [Architecture and API conventions](docs/ARCHITECTURE.md)
- [Docker deployment, backup and rollback](docs/DEPLOYMENT.md)
- [Synthetic demo walkthrough](docs/SYNTHETIC_DEMO.md)
- [Project status and verification](docs/PROJECT_STATUS.md)
- [Security and limitations](docs/SECURITY.md)
- [Architecture decisions](docs/DECISIONS.md)
- [Roadmap](docs/ROADMAP.md)
- [Learning guide](docs/LEARNING_GUIDE.md)
