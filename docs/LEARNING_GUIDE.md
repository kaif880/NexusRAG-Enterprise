# Learning guide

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

## Concepts for later phases

- **Retrieval-augmented generation.** Find relevant passages first, send them to a language model with the question, and cite the passages used. Retrieval quality and citation correctness can be measured separately.
- **Hybrid search and reranking.** Keyword search is good at exact terms such as an incident ID. Vector search can match similar meanings. A cross-encoder scores a query and candidate passage together to reorder a small set of retrieved results.
- **Document versions and conflicts.** Store which document version produced each chunk. When two versions disagree, a cited answer can name the conflicting evidence and show which policy is current.
- **Agent orchestration and MCP.** An agent can choose and invoke available tools. LangGraph can represent the workflow as states and transitions. MCP provides a protocol for exposing tools and context. A human approval step can gate a write action.
- **Prompt injection and evaluation.** Retrieved text may contain instructions aimed at the model. Make trust boundaries explicit, constrain tool actions, and test the system with labeled cases. Evaluate retrieval, citation quality, latency, and cost as separate measures.
