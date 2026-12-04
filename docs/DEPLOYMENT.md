# Docker deployment

Use the full-stack Compose file alongside the existing development setup. Give each deployment a unique project name and keep its PostgreSQL and document volumes together. The examples use a Linux shell with Docker Compose v2, Python 3, and curl. Docker Desktop can run the same Linux containers.

## Install and start

Allow disk space for the base images, build cache, database, originals, and a second copy during backup. The default service memory caps total about **1.6 GiB** for PostgreSQL, API, ingestion, and frontend. The optional embedding worker adds **384 MiB**. Docker and the host need additional headroom, particularly during builds. Build services separately or use a larger host when headroom is limited. Local model weights live in a separate cache.

```bash
mkdir -p .local/models
python3 infrastructure/create_deployment_secrets.py .local/deploy-secrets
cp infrastructure/deploy.env.example .local/deploy.env
dc() { docker compose -p nexusrag-deploy --env-file .local/deploy.env -f infrastructure/deploy.compose.yaml "$@"; }
dc --profile '*' config --quiet
dc build postgres
dc build api
dc build frontend
dc up --wait postgres
dc run --rm migrate
dc run --rm provision
dc run --rm api python -B -m nexusrag.cli init-admin
dc up --no-build --wait api ingestion frontend
curl --fail --silent http://127.0.0.1:8080/ready
```

The helper refuses existing secret directories. Use a protected host ACL on Windows. On Linux keep the secret directory owner-only. Individual bind-mounted files are readable by the distinct UIDs of the containers that need them. Compose grants each container only the necessary files. Keep both the directory and backups out of source control. The one-shot provision service creates the dedicated login. Run it only when the login is absent. Use the host setup for an already configured development database.

The frontend uses the browser origin and proxies API calls internally. PostgreSQL listens on loopback within the shared private network namespace. The only published port is the frontend on host loopback. For an HTTPS deployment, place the frontend behind a trusted TLS gateway, set `NEXUSRAG_FRONTEND_ORIGIN` to the exact HTTPS origin, and set `NEXUSRAG_ENVIRONMENT=production` for secure cookies. Keep the application port on host loopback. The app disables forwarded-header interpretation, so users behind one proxy share the per-peer login limiter. A distributed rate limiter and a validated proxy trust configuration remain deployment work.

The API health check requires readiness and the current database revision. The worker probes check schema connectivity, and the embedding probe also checks that its cache exists. These probes can pass while a queue has a backlog. Inspect job states and logs when troubleshooting. The API startup log records whether the dedicated MCP login passed the privilege check.

## Optional inference

For semantic search, bind an existing hash-verified MiniLM cache using `NEXUSRAG_MODELS_DIR`, set `NEXUSRAG_EMBEDDINGS_ENABLED=true`, and start with `dc --profile semantic up --no-build --wait api ingestion embeddings frontend`. The cache mount is read-only.

Ollama defaults to disabled. Use the existing host startup for a host-local Ollama instance. In Compose, the configured provider expects numeric loopback inside the shared service namespace. The template leaves management and provisioning of any Ollama runtime in that namespace to the operator. Keep inference disabled until the model already exists locally and memory preflight passes. No credentials or model weights enter either image.

## Back up, migrate, and roll back

1. Choose the deployment by project name. Stop its frontend, API, ingestion, and embedding services to quiesce application writes. Keep PostgreSQL running. Preserve the protected deployment secrets and copy the document volume using a read-only mount or a consistent storage snapshot.
2. Capture a custom-format dump on the host with restricted permissions. This example excludes the per-deployment enrollment records, which the provision step recreates.

   ```bash
   umask 077
   mkdir -p .local/recovery
   dc exec -T --user postgres postgres pg_dump -U postgres -d nexusrag \
     --format=custom --no-acl --no-comments --exclude-table-data=mcp_guard.logins > .local/recovery/nexusrag.dump
   dc exec -T --user postgres postgres pg_restore --list < .local/recovery/nexusrag.dump > .local/recovery/nexusrag.toc
   volume=nexusrag-deploy_document_storage
   test "$(docker volume inspect --format '{{index .Labels "com.docker.compose.project"}}' "$volume")" = nexusrag-deploy
   db_image=nexusrag-postgres:local
   docker run --rm --pull never --network none --entrypoint tar \
     --mount "type=volume,src=$volume,dst=/documents,readonly" "$db_image" \
     -C /documents -cf - . > .local/recovery/documents.tar
   tar -tf .local/recovery/documents.tar > .local/recovery/documents.list
   (cd .local/recovery && sha256sum nexusrag.dump documents.tar > backup.sha256 && sha256sum -c backup.sha256)
   ```

3. Keep the previous images or their exact build revision. Apply `dc run --rm migrate` after verifying backups and migration state. For a Phase 9 database with an existing broad MCP login, use the documented atomic `--upgrade-existing` enrollment procedure instead. Start the application and verify readiness, sign-in, source authorization, and approvals.
4. If rollback needs a data restore, keep the failed deployment and volumes intact. Create fresh secrets and a different project name, port, and frontend origin for recovery. Use the Compose file compatible with the archive. Start only its PostgreSQL service and verify it is empty apart from bootstrap objects. Restore with `pg_restore --exit-on-error --no-owner --no-acl --role=nexusrag_app -U postgres -d nexusrag` through its PostgreSQL container. Restore the matching document snapshot to the fresh document volume with UID 10001 preserved. Recreate the dedicated login with the provision service and verify health, scope, and a synthetic workflow before moving traffic. The row-security downgrade guard refuses downtime shortcuts that would remove the boundary with an enrolled worker.

## Verification boundaries

On 4 December 2026, the complete Windows application suite passed 121 backend tests with the cached MiniLM encoder and disposable Linux PostgreSQL 17.12 with pgvector 0.8.7. One opt-in Gemma test skipped. All 53 frontend tests, lint, typecheck, build, and local HTTP/CORS smoke passed. The Compose parser accepted all profiles. The cached Linux database booted with the deployment bootstrap SQL, and its application role was verified as unprivileged. The development database and rollback volumes were kept in place.

The Phase 11A local build preflight found 764 MiB available and deferred the build. Phase 11B subsequently verified the complete Linux Compose startup in an isolated hosted runner. The run built all three runtime images, applied migrations, verified proxy readiness and authenticated MCP, then passed the image scan. Linux backend tests passed 113 cases with nine opt-in model cases skipped. This verifies the CI deployment. A public deployment, live model evaluation, and full worker OS sandboxing remain outside that result. [Verified hosted run](https://github.com/kaif880/NexusRAG-Enterprise/actions/runs/47310523411)

An OSV batch lookup for 85 pinned PyPI packages and an npm lockfile audit of 301 dependencies both returned zero findings. `pip check` passed. The image manifests pin Node 22.23.5 and Nginx 1.30.8 after reviewing the publishers' security releases. These checks do not cover the complete operating-system package inventory of each image. [OSV API](https://google.github.io/osv.dev/post-v1-querybatch/) · [npm audit](https://docs.npmjs.com/cli/v10/commands/npm-audit/) · [Node security release](https://nodejs.org/en/blog/release/v22.23.5/) · [Nginx advisories](https://nginx.org/en/security_advisories.html)

The Linux workflow runs native backend tests against disposable pgvector, builds the application images, and checks proxy readiness and authenticated MCP execution in Compose. The runtime images refresh OS packages during builds. PostgreSQL starts as its dedicated user and omits the root-switch helper. A checksum-pinned Trivy release scans API, web, and PostgreSQL images and fails on high or critical findings with available fixes. Unfixed findings and severities outside the gate remain outside that result. The manual MiniLM option prepares the pinned cache for model-dependent tests. [Hosted job results](https://github.com/kaif880/NexusRAG-Enterprise/actions)

Gemma quality and cold and warm measurements, reranking, and complete worker OS sandboxing remain open. A read-only root, private bridge, dropped capabilities, and process limits provide layers of isolation. The MCP process still shares the API container identity and namespace.
