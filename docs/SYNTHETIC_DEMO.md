# Synthetic demonstration

Use an isolated local NexusRAG workspace with test-only accounts, a PostgreSQL database at the current migration, a dedicated scoped MCP login, and the existing MiniLM cache. The application needs an administrator to review proposals and an IT engineer assigned to a demo department to request them. Use separate browser sessions. Existing development databases and backups can stay in place. Keep all sample records synthetic. [Setup and service checks](../README.md#run-on-windows-powershell) · [MCP provisioning](../infrastructure/README.md#provision-the-mcp-login)

The Linux Compose setup can host the same walkthrough. Enable its semantic profile only with the existing MiniLM cache. Start with the deterministic commands below when local generation is unavailable. [Compose setup](DEPLOYMENT.md#install-and-start)

## Walk through the workspace

1. As the demo administrator, create an organization-visible collection named **Synthetic Gateway Runbooks**. In Knowledge Base, upload a UTF-8 file named `synthetic-gateway.txt` with this content:

   ```text
   Gateway connectivity can fail after a client session expires.
   Affected staff regain access by signing in again through the local recovery portal.
   Resolution action: refresh_client_session
   ```

2. Wait until the upload is published and semantic indexing is ready. As the demo engineer, open Intelligent Search, search for **How do staff recover access after a gateway session expires?**, and open the returned version. In AI Workflows, use **Retrieve sources** with the same query and inspect the actual tool outcome and request ID.
3. If an existing local model is enabled and its memory preflight passes, ask the same question in AI Assistant. A grounded response carries a validated quote. Open its citation to inspect the highlighted span. If the provider is unavailable or returns insufficient evidence, use the automated fixture below for the grounded-answer demonstration.
4. In the engineer's department, create **Earlier gateway connectivity**. Move it to **In progress**, then **Resolved**, with the note **The client session had expired and the user could not sign in.** Create a separate open incident named **Gateway connectivity** in the same department.
5. Open the current incident and select **Investigate incident**. Review the historical resolution and runbook citation. When the enabled provider returns a grounded hypothesis and selects the runbook directive, inspect the **Refresh client session** proposal and select **Submit for approval**. An unavailable provider can still return retrieved evidence. A grounded recommendation depends on sufficient evidence and a valid provider selection.
6. As the separate administrator, open **Approvals**, inspect the proposal and evidence, select **Approve plan**, then **Record approved plan**. Check the incident history for one **Approved plan recorded** entry. The ticket remains open and the resolution step stays manual.
7. As the administrator, open **Observability** and refresh. Match the retrieval workflow by the request ID from step 2. Inspect recent investigation, MCP tool, and approval execution outcomes. Window limits and restarts affect which traces appear. Token totals require provider reports. Cost and memory measurements are unavailable.

## Reproduce with deterministic answers

Set `NEXUSRAG_TEST_SERVER_URL` securely to a local `postgres` maintenance database that can create disposable pgvector databases. Use the existing MiniLM cache and run from the repository root.

```powershell
$env:NEXUSRAG_RUN_MODEL_TESTS = '1'
..venv\Scripts\python.exe -B .\scripts\evaluate-retrieval.py --rag-fixture --output .\.local\demo-rag.json
..venv\Scripts\python.exe -B -m pytest -q tests/backend/test_agent_orchestration.py::test_agent_api_enforces_current_permissions_and_read_only_routes tests/backend/test_investigations.py::test_investigation_real_mcp_scope_grounding_and_revocation tests/backend/test_approvals.py::test_scoped_two_person_approval_and_concurrent_execution
```

The commands run separate disposable scenarios. They exercise real ingestion, retrieval, MCP, authorization, recommendation submission, administrator decisions, sanitized traces, and single-record execution. Model outputs are deterministic where used. The Phase 10B report contains the results for these fixtures and the status of real-model measurements. [Evaluation and measurements](PHASE10B_EVALUATION.md)
