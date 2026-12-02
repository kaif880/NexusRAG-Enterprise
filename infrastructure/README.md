# Infrastructure

The development stack uses PostgreSQL 17 via `compose.yaml`, FastAPI on `127.0.0.1:8000`, and Vite on `127.0.0.1:5173`. Compose binds the database port to loopback and keeps data in a named volume. The official pgvector image makes the extension available to a future migration. The Phase 2 Alembic migration creates the identity schema and seeds its roles.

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

Continue with [migrations and administrator initialization](../README.md#migrate-and-initialize-the-administrator). Phase 2 runs on standard PostgreSQL. Installing pgvector separately becomes relevant when a later migration uses it.
