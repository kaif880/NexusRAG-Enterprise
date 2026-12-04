# NexusRAG Enterprise

Permission-scoped knowledge retrieval, grounded answers, and human-reviewed IT incident workflows.

NexusRAG Enterprise is a computer science portfolio project for Capgemini 2027 campus recruitment. The authenticated workspace supports document ingestion, version history, semantic, keyword, and hybrid search, and grounded answers with exact citations. LangGraph uses private MCP tools for read-only retrieval and incident investigation. A separate reviewer can approve an evidence-backed manual plan and record it in ticket history. Administrators can inspect bounded, sanitized execution metrics. [Roadmap](docs/ROADMAP.md)

## Core workflows

| Workflow | What you can verify |
| --- | --- |
| Knowledge Base and Search | Upload supported files, publish versions, compare search modes, and open authorized sources. |
| Grounded answers | Ask a question with an optional local provider, open exact citations, and inspect abstention when evidence is insufficient. |
| IT incidents and approvals | Investigate with read-only MCP tools, review an evidence-backed manual plan, and have a separate administrator record the approved plan. |
| Security and observability | Inspect audit records, request-correlated traces, and retained latency and outcome metrics. |

React, TypeScript, and Vite power the frontend. FastAPI, SQLAlchemy, Alembic, PostgreSQL, and pgvector provide the API, migrations, and storage. MiniLM runs through ONNX Runtime. LangGraph and the official MCP SDK coordinate local tools. Ollama is optional. The Linux container setup uses Docker Compose and Nginx. [Architecture and trust boundaries](docs/ARCHITECTURE.md)

## Verification and limitations

The full local regression recorded **121 backend tests passed, one opt-in Gemma test skipped, and 53 frontend tests passed**. The backend used a disposable Linux PostgreSQL container. Hosted Actions tracks the Linux application build, startup, integration, and image scans separately. [Project status](docs/PROJECT_STATUS.md) · [Actions](https://github.com/kaif880/NexusRAG-Enterprise/actions)

Semantic Search remains the default from the matched 32-query comparison. The deterministic RAG evaluation passed all seven cases. A real Gemma browser answer was recorded in Phase 5C. The subsequent memory preflight prevented a real-model quality batch and cold and warm measurements. Human review, reranking measurements, and full worker OS isolation remain open. Observability is process-local, and cost and memory measurements are unavailable. [Evaluation evidence](docs/PHASE10B_EVALUATION.md) · [Synthetic demo](docs/SYNTHETIC_DEMO.md)

## Run on Windows PowerShell

Use Python 3.13, Node.js 22.13 or later in the 22 LTS line, npm, and PostgreSQL 17 with pgvector for semantic search. The API and frontend bind to loopback.

For the separate full-stack Linux-container setup, see [Docker deployment, backup, and rollback](docs/DEPLOYMENT.md).

From the repository root, create the virtual environment and install the pinned dependencies. Public PyPI and npm registry access is needed for a fresh install.

```powershell
Set-Location 'D:\NexusRAG-Enterprise'
$projectPython = 'python'  # Set to the absolute path to Python 3.13 if it is off PATH.
& $projectPython --version
& $projectPython -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-dev.txt
npm.cmd --prefix .\frontend ci --ignore-scripts
```

If you are using the workspace-local portable Python created during verification, set `$projectPython = '.\.local\runtime\python\python.exe'` before creating the environment. If `.venv` already exists, use its interpreter directly. The commands do not require PowerShell activation or an execution policy change.

### Start PostgreSQL on a fresh Compose volume

Start Docker Desktop and confirm `docker info` can reach its daemon. Run the following from the repository root in the same terminal you will use for the API. The generated database password initializes a **fresh** Compose volume. For an existing volume, use its original database password. Keep any saved configuration in an ignored `backend/.env` or a secret manager.

```powershell
$env:POSTGRES_PASSWORD = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
$env:NEXUSRAG_JWT_SECRET = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
docker compose -f .\infrastructure\compose.yaml up -d --wait
$env:NEXUSRAG_DATABASE_URL = 'postgresql+psycopg://nexusrag_local:' + $env:POSTGRES_PASSWORD + '@127.0.0.1:5432/nexusrag'
```

If Docker is unavailable, see the Windows PostgreSQL setup in [infrastructure](infrastructure/README.md). Use the same application commands below with the resulting database URL.

### Resume this workspace's pgvector database

The ignored `backend/.env` in this workspace selects PostgreSQL with pgvector on `127.0.0.1:55433`. If it is stopped, open Docker Desktop and run `docker start nexusrag-phase4-verify-postgres-1` to reuse the existing container and volume. The portable database on `55432` is retained for rollback. See the [rollback procedure](infrastructure/README.md#roll-back-this-workspaces-phase-4-cutover) before restoring the original configuration and using the commands below. Fresh checkouts can use Compose or an installed PostgreSQL server.

```powershell
$pgRoot = (Resolve-Path '.\.local\postgres17').ProviderPath
$pgCtl = Join-Path $pgRoot 'bin\pg_ctl.exe'
$pgData = Join-Path $pgRoot 'phase2-data'
& $pgCtl status -D $pgData
if ($LASTEXITCODE -ne 0) {
    & $pgCtl start -w -D $pgData -l (Join-Path $pgRoot 'phase2-postgres.log') -o '-h 127.0.0.1 -p 55432'
}
```

### Migrate and initialize the administrator

Run from the repository root. `init-admin` prompts for an email with a standard domain, a display name, and a password of 12 to 128 characters. Use an email like `admin@example.com` for local testing. The password is entered twice with terminal echo disabled. The command identifies invalid fields and refuses to create a second active administrator.

```powershell
.\.venv\Scripts\python.exe -m alembic -c .\backend\alembic.ini upgrade head
.\.venv\Scripts\python.exe -m alembic -c .\backend\alembic.ini current
Push-Location .\backend
try { ..\.venv\Scripts\python.exe -m nexusrag.cli init-admin } finally { Pop-Location }
```

Configure overrides with environment variables or the ignored files `backend/.env` and `frontend/.env.local`. Examples are committed beside each app. Restart the affected dev server after a change. Vite reads the API URL when building the production bundle.

### Start, inspect, and stop the workspace

After installing dependencies and applying the migrations, run these commands from the repository root in PowerShell 7.

```powershell
Set-Location 'D:\NexusRAG-Enterprise'
& .\scripts\Start-NexusRAG.ps1
& .\scripts\Start-NexusRAG.ps1 -Status
& .\scripts\Stop-NexusRAG.ps1
```

Start checks the configured database and migration head, then launches the API, Vite, and ingestion worker in the background. It adds the embedding worker when embeddings are enabled. Start this workspace's Docker database separately. The launcher can start the portable cluster when configured for `127.0.0.1:55432`. Status reports the configured loopback database port. Stop targets only processes recorded by these scripts. Logs are under `.local/dev-services-8000-5173/`. If the usual ports are in use, pass `-ApiPort` and `-FrontendPort` consistently to start, status, and stop, and configure the exact alternate frontend origin in `NEXUSRAG_CORS_ORIGINS`. Use the following manual commands if you prefer separate terminals.

In terminal 1, start the backend from the repository root.

```powershell
Set-Location 'D:\NexusRAG-Enterprise'
.\.venv\Scripts\python.exe -m uvicorn nexusrag.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

In terminal 2, start the frontend.

```powershell
Set-Location 'D:\NexusRAG-Enterprise'
npm.cmd --prefix .\frontend run dev
```

For manual startup, open a third terminal for the worker.

```powershell
Set-Location 'D:\NexusRAG-Enterprise\backend'
..\.venv\Scripts\python.exe -m nexusrag.ingestion.worker
```

| Service | URL |
| --- | --- |
| Frontend | <http://127.0.0.1:5173> |
| API liveness | <http://127.0.0.1:8000/health> |
| Database readiness | <http://127.0.0.1:8000/ready> |
| Interactive API docs | <http://127.0.0.1:8000/docs> |
| OpenAPI JSON | <http://127.0.0.1:8000/openapi.json> |

Use the exact frontend URL in the table. `localhost` is a different browser origin from `127.0.0.1`. Keep `NEXUSRAG_CORS_ORIGINS` in sync if you change the frontend origin. Swagger UI loads its display assets from a public CDN. The OpenAPI JSON is served locally.

Sign in with the administrator you initialized. Use **User Management** to create accounts and assign roles, **Departments** to manage department records, and **Security & Audit** to review events. The shell checks the API when it opens. In Overview, use **Check again** or **Retry** to make a fresh liveness request. For manual startup, press `Ctrl+C` in each service terminal to stop it.

In **Knowledge Base**, create a collection and upload PDF, DOCX, TXT, CSV, or Markdown. The default upload limits are five files per batch and 10 MiB per file. Open a document's details to inspect its text, chunks, source locations, and versions. A scanned PDF needs OCR before extraction. The AI Assistant uses authenticated retrieval and optional local generation. Conversation turns stay in page memory.

## Enable local semantic search

Use a PostgreSQL 17 instance with the `vector` extension available. The checked-in Compose image ships pgvector. Provision the extension in the selected database as a database administrator before applying Alembic revision `20261202_0003` with the application role. The [database setup and rollback notes](infrastructure/README.md) describe the isolated setup. Coordinate a connection change before switching a database that already contains data.

Run the following from the repository root. The CPU wheels and dependency cache live in the workspace. The download command verifies the pinned official ONNX export and tokenizer before enabling offline inference.

```powershell
$env:PIP_CACHE_DIR = Join-Path (Get-Location) '.local\pip-cache'
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-embeddings.txt
Push-Location .\backend
..\.venv\Scripts\python.exe -m nexusrag.embeddings.cache
Pop-Location
```

Set `NEXUSRAG_EMBEDDINGS_ENABLED=true` for the migrated pgvector database. Start the workspace with `scripts/Start-NexusRAG.ps1`. The launcher starts the additional embedding worker and the normal shutdown command stops it. The worker also queues previously published documents. Knowledge Base reports indexing status separately from file processing. **Intelligent Search** ranks accessible passages and links to their source versions. Embedding inference runs on the host CPU, so Docker only needs memory for PostgreSQL.

Set `NEXUSRAG_RUN_MODEL_TESTS=1` to include the real model tests after preparing the cache. The retrieval benchmark uses a disposable pgvector database on `NEXUSRAG_TEST_SERVER_URL` and a synthetic corpus. [Evaluation methodology](docs/RETRIEVAL_EVALUATION.md)

## Hybrid retrieval

In **Intelligent Search**, choose **Hybrid** to combine PostgreSQL keyword matches and MiniLM similarity, or **Keyword** for full-text search without the model. Exact **Semantic** search remains the default. All three modes link results to their published source versions. Upgrade a pgvector database to Alembic revision `20261203_0004` to add the GIN full-text index. The retrieval queries can also run on the Phase 4 schema while that index is pending.

Run the Phase 5A comparison on the existing synthetic fixture from the project virtual environment. Set `NEXUSRAG_TEST_SERVER_URL` to a loopback maintenance database with pgvector available. The runner creates and removes its own scratch database.

```powershell
.\.venv\Scripts\python.exe .\scripts\evaluate-retrieval.py --hybrid
```

## Grounded answers API

Answer generation is opt-in. Start an existing Ollama runtime with an already cached local GGUF model. Keep the cache on the workspace drive and use loopback with cloud features disabled. For the local verification layout on Windows, run this in a separate terminal from the repository root.

```powershell
$env:OLLAMA_MODELS = Join-Path (Get-Location) '.local\ollama-models'
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_NUM_PARALLEL = '1'
ollama serve
```

In the ignored `backend/.env`, enable embeddings and set `NEXUSRAG_ANSWER_PROVIDER=ollama`, `NEXUSRAG_ANSWER_OLLAMA_ORIGIN=http://127.0.0.1:11435`, and `NEXUSRAG_ANSWER_MODEL=gemma3:4b` for the cached model used in verification. The 8 GiB development host uses `NEXUSRAG_ANSWER_CONTEXT_TOKENS=1024` and `NEXUSRAG_ANSWER_TIMEOUT_SECONDS=180` to allow for cold starts. Restart the API to load those settings.

Open **AI Assistant** to submit a question and review its sources. Citations open the Knowledge Base in a new tab and highlight the quoted text after a fresh access check. Conversation history is held in memory on the page. Each question is answered independently.

The authenticated `POST /api/v1/answers` API accepts `question` and optional `collection_id` or `document_id` filters. It returns verified quotations or an insufficient-evidence response, with retrieval, model, and total pipeline timings. The default `NEXUSRAG_ANSWER_KEEP_ALIVE_SECONDS=0` unloads the model after a response. It can be set to up to 60 seconds for a warm model where memory permits. The integration test uses synthetic documents and runs only with `NEXUSRAG_RUN_LLM_TESTS=1` and a local Gemma server on port `11435`.

## Read-only agent API

Send `POST /api/v1/agents/run` with a bearer access token. For `retrieve` or `answer`, send `query` and optional collection or document IDs. For `investigate`, send the incident ID. The API checks current permissions for the chosen workflow, and MCP requires its dedicated scoped database login. Retrieval uses the MiniLM index. Grounded answers use the configured local provider and validated citations. Results include the request ID, step count, latency, and tool outcomes. [Graph behavior and limits](docs/ARCHITECTURE.md#phase-6d-agent-security) · [MCP provisioning](infrastructure/README.md#provision-the-mcp-login)

### Incidents & Tickets

Use the current Alembic revision for the ticket queue, approvals, and scoped MCP tools. Follow the setup or deployment migration procedure for the intended database. Administrators can work across departments, and IT engineers work in their own department. Use **New ticket** to report an incident or support request, then select its ticket ID to open its details, assignment, and history. [Incident lifecycle](docs/ARCHITECTURE.md#phase-7a-incidents-and-support-tickets) · [Migration and recovery](docs/DEPLOYMENT.md#back-up-migrate-and-roll-back)

Choose **Investigate incident** in the ticket details to retrieve authorized historical resolutions and published knowledge. With the local answer provider enabled, the report can suggest possible causes and manual diagnostic checks grounded in quoted evidence. [Investigation workflow](docs/ARCHITECTURE.md#phase-7b-read-only-investigation)

## Local checks

The Phase 10B report records the integration suites, synthetic RAG and agent evaluations, and local inference limits. Phase 5D provides the matched retrieval comparison and guarded Windows Ollama runner. [Integration and evaluation report](docs/PHASE10B_EVALUATION.md) · [Retrieval comparison and runner](docs/RAG_EVALUATION_PHASE5D.md)

Run from the repository root. Start both servers before running the smoke check.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest
npm.cmd --prefix .\frontend run lint
npm.cmd --prefix .\frontend test
npm.cmd --prefix .\frontend run typecheck
npm.cmd --prefix .\frontend run build
& .\scripts\smoke.ps1
```

To include the PostgreSQL suite, set `NEXUSRAG_TEST_SERVER_URL` to the local server's `postgres` maintenance database on an isolated test cluster with pgvector available. The test role must create disposable databases and enable `vector` in them. Use the `postgresql+psycopg` driver and a loopback hostname. The suite creates and cleans up a uniquely named database for each case. With the variable unset, Pytest skips PostgreSQL integration cases. Never point migration downgrade commands at a database containing project data.

## Documentation

- [Synthetic demonstration and reproducible commands](docs/SYNTHETIC_DEMO.md)
- [Architecture and API conventions](docs/ARCHITECTURE.md)
- [Project status and verification](docs/PROJECT_STATUS.md)
- [Roadmap](docs/ROADMAP.md)
- [Architecture decisions](docs/DECISIONS.md)
- [Security](docs/SECURITY.md)
- [Interview learning guide](docs/LEARNING_GUIDE.md)
- [Repository engineering instructions](AGENTS.md)
