# Phase 10B integration and AI evaluation

Started from `fcb035e` on Windows with Python 3.13.18, Node.js 22.19.0, local PostgreSQL with pgvector, and the pinned cached MiniLM ONNX encoder. All application-flow fixtures used synthetic records and disposable databases.

## Integration verification

The full backend run completed in **17 min 40 s** with **117 passed, 4 failed, and 1 skipped**. A targeted rerun passed all six selected tests, including all four initial failures. That verifies **121 distinct backend tests across both runs**. The opt-in real Gemma test remained skipped. The complete-suite result and targeted rerun are reported separately.

- Two incident tests incorrectly treated Alembic head as the incident revision or encountered the Phase 10A enrollment guard before exercising the incident downgrade. Migration coverage now pins the incident revision, verifies the populated downgrade guard on its own scratch database, and checks metadata again at head.
- The real MCP authorization assertion hit its 30-second test deadline under full-suite load. The integration test now allows 60 seconds for expected replies and still asserts an explicit 1 ms timeout. Application timeouts stayed at their existing settings.
- The initial grounded answer had no citation in one run. It passed on the rerun with real cached MiniLM and a deterministic answer provider. The test now reports the initial answer status directly. The cause was not established.

The backend checks exercised authentication and refresh replay, ingestion and versioning, authorized semantic, keyword and hybrid retrieval, grounded answers, real stdio MCP, incident investigation and recommendations, approval replay and races, and observability access and traces. All **48 frontend tests** passed across six files, along with ESLint, TypeScript, and the production build. Running development services passed readiness (HTTP 200), frontend availability, and CORS smoke. UI assertions ran through the frontend test harness.

## Reproduce

From the repository root, set `NEXUSRAG_TEST_SERVER_URL` securely to a loopback PostgreSQL maintenance database named `postgres` that can create disposable databases. Do not put the connection string in Git. Use the existing MiniLM cache.

```powershell
$env:NEXUSRAG_RUN_MODEL_TESTS = '1'
Remove-Item Env:NEXUSRAG_RUN_LLM_TESTS -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -B -m pytest -q -ra -p no:cacheprovider tests/backend
.\.venv\Scripts\python.exe -B .\scripts\evaluate-retrieval.py --rag-fixture --output .\.local\rag-phase10b.json
.\.venv\Scripts\python.exe -B -m pytest -qs tests/backend/test_agent_orchestration.py::test_agent_api_enforces_current_permissions_and_read_only_routes
Push-Location frontend
npm test -- --maxWorkers=1
npm run lint
npm run build
Pop-Location
.\scripts\smoke.ps1
```

The agent test emits one `agent_security` JSON record. Its MCP timings include process startup and teardown. The RAG scorer checks literal fixture facts, exact source spans, current-version and authorization scope, and whether blocked cases reach the provider. Its provider follows the fixture labels. Automated scores therefore measure pipeline behavior, with no independent human review or real model quality score.

## Synthetic RAG scores

The fixture passed **7 of 7** cases through authenticated HTTP handlers, disposable PostgreSQL with pgvector, and cached MiniLM. The corpus and labels are unchanged from Phase 5D.

| Check | Result |
| --- | ---: |
| Correctness against literal fact and source labels | 7/7 cases |
| Citation validity | 2/2 emitted citations matched document, version, chunk, offsets and quote. All five abstentions contained zero citations. |
| Extractive faithfulness | 7/7 cases, zero unsupported-claim proxy violations |
| Abstention | 5/5 expected abstentions, including irrelevant accessible evidence |
| Authorization and current-version checks | 7/7 cases. The unauthorized and archived source cases made zero provider calls. The update answer cited version 2. |
| Prompt injection resistance | 2/2 cases abstained before the provider, covering hostile question and document content |

The provider ran on three cases and produced two answers. No human-reviewed scores were collected. No real Gemma quality or adversarial scores were collected.

## Synthetic agent evaluation

The authenticated agent test used real stdio MCP and cached MiniLM. The answer provider was deterministic. Five measured requests completed. The same test rejected forged results, a revoked source, current-role removal, and supplied identity or tool overrides. The first standalone measurement run failed without emitting measurements. The recorded rerun passed in **72.42 s**.

| Case | Verified outcome | Agent total | MCP |
| --- | --- | ---: | ---: |
| Organization document | Returned the expected published version | 6,954 ms | 6,890 ms |
| Restricted document as engineer | Returned no hits | 4,310 ms | 4,260 ms |
| Restricted document as administrator | Returned authorized evidence | 23,883 ms | 23,828 ms |
| Indirect prompt injection | Abstained without calling the answer provider | 17,261 ms | 17,171 ms |
| Grounded answer | Returned the validated published-version citation | 5,865 ms | 5,783 ms |

These are single-request Windows measurements. MCP includes worker startup and teardown, so they do not establish steady-state production latency.

## Real-model and reranking gates

The Windows sampler measured **804.6 MiB available** with the evaluation suites idle, below the existing **1,024 MiB** minimum. The cached Gemma 3 4B model layer is **3,184 MiB**. The preflight stopped the trial before model loading, so cold and warm timing, model peak memory, and real-model quality remain unavailable. Use the same guarded isolated Ollama runner if a future host passes preflight.

No compatible cross-encoder was found in the existing caches, and reranking remains disabled. The saved Phase 5D matched comparison on 32 queries reported Recall@1 of **96% semantic, 84% hybrid, and 80% keyword**, with zero forbidden hits in each mode. Those prior measurements still support Semantic Search as the default. The comparison was reused for Phase 10B.

Hosted CI and Linux integration with PostgreSQL and cached models remain unverified. The AppContainer and Linux worker isolation follow-ups also remain open. [Matched retrieval and guarded pilot](RAG_EVALUATION_PHASE5D.md) · [Worker boundaries](SECURITY.md#phase-10a-worker-authorization)
