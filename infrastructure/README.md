# Infrastructure

## Provision the MCP login

Use a fresh login name and a generated password. Configure `NEXUSRAG_MCP_DATABASE_URL` in protected local configuration with the same numeric-loopback host, port, and database as `NEXUSRAG_DATABASE_URL`. Set `NEXUSRAG_MCP_PROVISION_URL` temporarily through a protected environment. The provisioning connection needs role creation and grant privileges on that database. From the workspace root, run `.\.venv\Scripts\python.exe -B scripts/provision-mcp-worker.py` and remove the provisioning variable afterward.

For a new login, migrate to the current revision first. For an existing Phase 9 deployment with a dedicated login, verify a protected backup and run the same script with `--upgrade-existing`. It applies revision `20261204_0008` and replaces the old grants in one transaction. If restoring a pre-Phase 10A backup, keep the old worker login disabled until row authorization and scoped grants are restored. See the sample environment file for MCP budgets and AI policy settings. [Worker permissions and isolation](../docs/SECURITY.md#phase-10a-worker-authorization)

Use `.\scripts\NexusRAG-Services.ps1 -Action RestartApi -ApiPort 8000 -FrontendPort 5173` from the workspace root to restart only the managed API. Its startup log records `mcp_login_verified` when the restricted login passes the privilege check. An unavailable login leaves MCP requests fail-closed.

Monitoring retains up to `NEXUSRAG_METRICS_SAMPLE_LIMIT` events within `NEXUSRAG_METRICS_RETENTION_SECONDS` in each API process. The defaults are 4,096 events and one hour. The dashboard shows the last 50 traces. HTTP operation and internal stage counts overlap. Approval execution counts are requests, including successful idempotent replies. Provider token totals cover only attempts that returned the relevant count. Cost and memory measurements are unavailable.

The development stack uses PostgreSQL 17 via `compose.yaml`, FastAPI on `127.0.0.1:8000`, and Vite on `127.0.0.1:5173`. Compose binds the database port to loopback and keeps data in a named volume. The official image provides pgvector for the Phase 4 migration.

## Preserve an existing development database

Keep the source connection and files in place. Take a custom-format PostgreSQL backup into a protected directory. Restore it into a separate PostgreSQL 17 database using a restricted application owner and reapply target-specific database grants as appropriate. Verify the archive checksum, schema revision, administrator, row counts and fingerprints, access grants, and normal application behavior. The file store remains a separate backup responsibility. Bootstrap test passwords over local peer authentication and keep the backup and credential files outside container mounts.

On the restored target, create `vector` as a database administrator and apply Alembic revision `20261202_0003` with the application role. Verify its `vector(384)` schema, backfill, authorized retrieval, and browser behavior. The active connection changes only after owner approval.

## Roll back this workspace's Phase 4 cutover

The development connection uses the existing pgvector container on port `55433`. The original portable cluster on `55432` and the PostgreSQL dump remain available. The restricted backup directory under `.local` contains `backend.env.before-phase4-cutover`, the exact previous application configuration.

Stop the managed API and workers before rollback. Preserve the restored database and its volume, and back up the shared original-file store before running the ingestion worker against the older database. Reconcile any writes made on `55433` since cutover. Restore the protected configuration to the ignored `backend/.env` with its access restrictions intact. It selects port `55432` with embeddings disabled. Start the workspace and verify `/ready`.

## Windows without Docker

Use a PostgreSQL 17 installation with a local server listening on `127.0.0.1:5432`. Obtain installer approval before making system changes. The official Windows installer provides PostgreSQL, `psql`, and a Windows service. [PostgreSQL Windows downloads](https://www.postgresql.org/download/windows/)

Connect with the PostgreSQL administrator configured when the server was initialized. Add a new project role and database from the `psql` prompt. Choose a strong password at the `\password` prompt. Use a fresh role and database name if these names are already in use.

```powershell
& 'C:\Program Files\PostgreSQL\17\bin\psql.exe' -h 127.0.0.1 -p 5432 -U postgres -d postgres
```

```sql
CREATE ROLE nexusrag_local LOGIN;
\password nexusrag_local
CREATE DATABASE nexusrag OWNER nexusrag_local;
\q
```

In the PowerShell terminal that will run the API, supply the role password and a generated signing key. `Read-Host -MaskInput` is available in PowerShell 7.

```powershell
$dbPassword = Read-Host 'PostgreSQL application role password' -MaskInput
$env:NEXUSRAG_DATABASE_URL = 'postgresql+psycopg://nexusrag_local:' + [Uri]::EscapeDataString($dbPassword) + '@127.0.0.1:5432/nexusrag'
$env:NEXUSRAG_JWT_SECRET = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
Remove-Variable dbPassword
```

Continue with [migrations and administrator initialization](../README.md#migrate-and-initialize-the-administrator). Phase 3 can run on standard PostgreSQL at `20261202_0002`. The embedding schema requires pgvector binaries and extension provisioning.
