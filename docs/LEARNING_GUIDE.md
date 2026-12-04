# Learning guide

## Semantic retrieval in Phase 4

| Concept | How to explain it |
| --- | --- |
| Embedding and dimensions | An embedding is a list of numbers that summarizes patterns in the text. MiniLM produces 384 coordinates per passage and query. Each coordinate is part of the representation. |
| Tokenization | The model splits text into tokens, often words or parts of words. A 900-character chunk can exceed the model's 256-token input. Token offsets let the worker create overlapping passages without losing the original source. |
| Sentence Transformers and ONNX | The reference library pools token outputs into a passage vector. The application runs the publisher's ONNX encoder export and uses the same attention-masked mean pooling. L2 normalization makes the vector length one. |
| Vector database | PostgreSQL stores vectors in pgvector columns and can rank rows by distance. It also joins each vector to the source document and its permissions. |
| Cosine similarity | Cosine similarity measures the angle between vectors. Pgvector gives cosine distance, so the API returns `1 - distance`. A similarity score expresses alignment on a scale from −1 to 1. |
| Nearest-neighbor search | Exact search computes distances for all eligible passages. HNSW traverses a graph to reach nearby candidates sooner on some workloads. The graph takes time and memory to build. Approximate search may miss eligible neighbors. |
| Recall@K and MRR | Recall@K measures the fraction of judged relevant sources found within the first K results. Mean Reciprocal Rank averages the reciprocal of the first relevant rank across queries. |
| Retrieval authorization | Database predicates restrict candidate versions by the current user's collection and document access before results leave PostgreSQL. A revoked grant takes effect while vectors remain stored. |
| Retrieval and RAG | Semantic retrieval returns relevant source text. A full RAG system also passes that evidence to a generation model and checks that the resulting answer is grounded in the cited sources. |

## Follow one request

Open the frontend and look at `/health` in your browser's Network panel. The browser fetches a JSON response from the Python process. Vite serves frontend files during development. Uvicorn accepts HTTP connections and runs the FastAPI application. FastAPI resolves the route and serializes the response using its Pydantic model.

Change the backend state while the frontend is open. Stop the API, click **Check again**, restart the API, and click **Retry**. Explain how a pending promise, a failed request, and a validated response map to the three UI states. The frontend aborts requests when the component unmounts and applies a five-second timeout so the UI can recover.

## What to explain in an interview

| Concept | How it appears in NexusRAG |
| --- | --- |
| HTTP and API contracts | A `GET` request reads state. A `200` response means it succeeded. OpenAPI describes routes and schemas in a machine-readable format. |
| Runtime validation | TypeScript helps when writing code and its types are erased at runtime. The frontend checks the real JSON. Pydantic validates configured settings and represents backend responses. |
| Browser origins and CORS | An origin consists of scheme, hostname, and port. The local frontend and backend use separate ports, so FastAPI must authorize the frontend origin for the browser to expose the response. |
| Liveness and readiness | Liveness asks whether a process can answer. Readiness asks whether it can serve real traffic given its dependencies. Phase 0 can demonstrate liveness directly. |
| Request correlation | Match the API's `X-Request-ID` response header to the JSON request log. Logs can be queried by fields such as status code and duration. |
| Virtual environments and locks | A virtual environment isolates Python dependencies from other projects. Exact requirements and npm's lockfile recreate the dependency versions used by the project. |
| Testing layers | Pytest checks the API with an in-process client. Vitest controls the network responses to exercise React state. A real-browser check verifies that both live servers work together under browser CORS rules. |
| Access control | Authentication answers who the caller is. Authorization checks what the caller may access or change. RBAC assigns permissions through roles. |

## Frontend concepts in Phase 1

| Concept | What to demonstrate |
| --- | --- |
| Nested client-side routing | Open `/knowledge-base` directly and navigate to Settings. The router replaces the route content while the shell and its last health result stay mounted. A production static host must return the SPA entry point for these URLs. |
| Error boundaries | A child route error replaces that page with a recovery view. Navigation outside the boundary remains available. |
| Reusable design tokens | Switch themes on Settings and inspect a panel. The panel consumes semantic names such as `--surface` and `--text`, whose values change for each theme. |
| Keyboard focus | Open page search with Ctrl+K or ⌘+K. The dialog moves focus to the input, arrow keys update the active option, and Enter opens the route and focuses its content. Escape dismisses the dialog. |
| Responsive layout | Resize across desktop, tablet, and mobile. A viewport breakpoint switches the navigation pattern. A container query reflows cards based on the width left for content. |
| State and persistence | Reload after changing theme or sidebar mode. The provider restores validated preferences from local storage. Assistant drafts live in page state and disappear when the page is left. |
| Explicit service states | Compare **Check again** with the Assistant's pending, cancelled, and insufficient-evidence responses. The health probe checks liveness. The Assistant uses authenticated retrieval and optional local generation. |

For a repeatable walkthrough, start with a synthetic runbook and trace its version from ingestion through a cited answer, a read-only investigation, separate human approval, and the process-local telemetry window. The test commands use deterministic providers where needed. [Synthetic demonstration](SYNTHETIC_DEMO.md)

## Database and identity concepts in Phase 2

| Concept | What to explain |
| --- | --- |
| PostgreSQL | A relational database that stores typed rows and enforces constraints. Compare the process-only `/health` request with `/ready`, which opens a database connection. |
| ORM | SQLAlchemy maps Python objects to tables. A request-scoped session loads records and groups pending changes before commit. |
| Migration | A versioned database change. Alembic upgrades an empty database, seeds roles, and records the current revision. Downgrades are exercised only on scratch databases. |
| Primary and foreign keys | A primary key identifies a row. A foreign key requires a referenced row to exist. The user-role assignment uses both IDs as a composite key to prevent duplicates. |
| Normalization | Store each role and department once, then reference them. Renaming a department updates its single record. |
| Indexing | An index speeds lookups at the cost of storage and extra work on writes. A unique index also prevents duplicates, such as two live tokens in one session family. |
| Transaction | Changes succeed or roll back together. Deactivation, session revocation, and audit recording commit as one unit. An advisory lock serializes decisions that could remove the last active administrator. |
| Password hashing | Argon2id uses a salt and intentionally costly computation. Login verifies a stored hash without storing or recovering the password itself. |
| JWT | A signed set of claims with an expiry. The API also checks current session state, so a correctly signed token stops working when its session is revoked. |
| Authentication and authorization | Authentication establishes who is calling. Authorization decides whether that caller can perform an operation. An employee can sign in, while the audit log requires a separate permission. |
| RBAC | Roles grant permissions. FastAPI enforces the permission, while React uses the permission list to show useful navigation. |
| CSRF | A browser may attach cookies when a hostile page causes a request. SameSite, exact origin validation, and the required custom header help reject unintended cookie-authenticated writes. |

## Ingestion concepts in Phase 3

| Concept | What to explain |
| --- | --- |
| Ingestion and ETL | Extract readable text from an uploaded file, transform it into normalized text and chunks, then load the results into PostgreSQL alongside the version. |
| Text extraction | A PDF parser reads the text layer, DOCX reads paragraph XML, CSV reads quoted records, and TXT or Markdown decodes Unicode text. A scanned PDF may contain only images and requires OCR before it can provide text. |
| Data preprocessing | Normalize Unicode and whitespace while retaining paragraph, page, and heading boundaries. Read only required archive members and reject files that exceed parsing limits. |
| Metadata | A file's uploader, checksum, version, visibility, and source locations explain where a piece of text came from and who can read it. |
| Content hashing | SHA-256 summarizes raw bytes. Two files with identical bytes produce the same digest, regardless of filename. A file edited or re-encoded can have the same meaning and a different digest. |
| Chunk size and overlap | Start with at most 900 Unicode characters per chunk and 150 characters of overlap. Prefer paragraph breaks and then spaces. Larger chunks provide more context while making a match less precise. Overlap preserves boundary context and increases storage and retrieval redundancy. |
| Idempotency | Reprocessing the same version should produce the same chunk IDs and ordering. A lease token protects publication after an interruption, and one database transaction commits the result. |
| Document authorization | Check the parent collection and document before returning details or content. Reuse the same access predicates when later ranking and retrieving passages. |
| Grounded retrieval preparation | A future answer can cite a particular version, chunk, page, heading, or row. If a document changes, the cited source remains traceable to the older retained version. |

Try demonstrating this with a short Markdown checklist and a CSV sample containing quoted fields. Upload both files, inspect the headings and row references in the resulting chunks, then submit a damaged replacement and show that the published version stays available.

## Phase 6D exercise

Follow a workflow from the signed session through LangGraph, the private MCP worker, and back to the API. Compare an engineer allowed to run the workflow with an employee allowed to read the same document. Observe how a syntactically valid tool response can still reference content outside the caller's scope. A fresh database authorization check protects the API response at that point.

From the repository root, use the workspace environment to run the synthetic evaluation. Configure `NEXUSRAG_TEST_SERVER_URL` securely for a PostgreSQL server that can create disposable pgvector databases. Set `NEXUSRAG_RUN_MODEL_TESTS=1` to include the cached MiniLM end-to-end checks.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -qs tests/backend/test_agent_security.py tests/backend/test_agent_orchestration.py tests/backend/test_mcp_tools.py
```

The evaluation runs the real stdio protocol with both the application worker and a synthetic peer. It records worker and graph latency and checks SQL-backed authorization, cancellation, process exit, and slot reuse. The answer fixture is deterministic and uses the same grounded-answer verification as the application. [Recorded evaluation results](PROJECT_STATUS.md#phase-6d-agent-security-and-evaluation)

## Concepts for later phases

- **Retrieval-augmented generation.** Find relevant passages first, send them to a language model with the question, and cite the passages used. Retrieval quality and citation correctness can be measured separately.
- **Hybrid search and reranking.** Keyword search is good at exact terms such as an incident ID. Vector search can match similar meanings. A cross-encoder scores a query and candidate passage together to reorder a small set of retrieved results.
- **Document versions and conflicts.** Store which document version produced each chunk. When two versions disagree, a cited answer can name the conflicting evidence and show which policy is current.
- **Agent orchestration and MCP.** An agent can choose and invoke available tools. LangGraph can represent the workflow as states and transitions. MCP provides a protocol for exposing tools and context. A human approval step can gate a write action.
- **Prompt injection and evaluation.** Retrieved text may contain instructions aimed at the model. Make trust boundaries explicit, constrain tool actions, and test the system with labeled cases. Evaluate retrieval, citation quality, latency, and cost as separate measures.
