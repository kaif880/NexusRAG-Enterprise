"""Apply database row authorization to enrolled MCP logins."""

from alembic import op

revision = "20261204_0008"
down_revision = "20261203_0007"
branch_labels = None
depends_on = None

SCOPE = {
    "users": "id = (SELECT id FROM mcp_guard.actor())",
    "user_roles": "user_id = (SELECT id FROM mcp_guard.actor())",
    "roles": "EXISTS (SELECT FROM mcp_guard.actor())",
    "document_collections": "mcp_guard.collection_allowed(id)",
    "documents": "mcp_guard.document_allowed(id)",
    "document_access_permissions": (
        "user_id = (SELECT id FROM mcp_guard.actor()) AND mcp_guard.document_allowed(document_id)"
    ),
    "document_versions": "mcp_guard.version_allowed(id)",
    "document_chunks": "mcp_guard.version_allowed(version_id)",
    "ingestion_jobs": "mcp_guard.version_allowed(version_id)",
    "embedding_jobs": "mcp_guard.version_allowed(version_id)",
    "embedding_passages": "mcp_guard.version_allowed(version_id)",
    "incidents": "mcp_guard.incident_allowed(id)",
    "incident_events": "mcp_guard.incident_allowed(incident_id) AND resolution IS NOT NULL",
}


def upgrade() -> None:
    op.execute("CREATE SCHEMA mcp_guard")
    op.execute("CREATE TABLE mcp_guard.logins (role_name name PRIMARY KEY)")
    op.execute("""
        CREATE FUNCTION mcp_guard.worker_login() RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT EXISTS (SELECT FROM mcp_guard.logins WHERE role_name = session_user)
        $$
    """)
    op.execute("""
        CREATE FUNCTION mcp_guard.actor() RETURNS TABLE(id uuid, department_id uuid, admin boolean, it_access boolean)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT u.id, u.department_id,
                 EXISTS (SELECT FROM public.user_roles ar WHERE ar.user_id = u.id AND ar.role_code = 'admin'),
                 EXISTS (SELECT FROM public.user_roles r
                         WHERE r.user_id = u.id AND r.role_code IN ('admin', 'it_engineer'))
          FROM public.users u
          JOIN public.refresh_sessions s ON s.user_id = u.id
          WHERE mcp_guard.worker_login() AND u.is_active AND s.revoked_at IS NULL
            AND s.expires_at > statement_timestamp()
            AND u.id = nullif(current_setting('nexusrag.mcp_user', true), '')::uuid
            AND s.family_id = nullif(current_setting('nexusrag.mcp_family', true), '')::uuid
        $$
    """)
    op.execute("""
        CREATE FUNCTION mcp_guard.collection_allowed(candidate uuid) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT EXISTS (
            SELECT FROM mcp_guard.actor() a, public.document_collections c
            WHERE a.it_access AND c.id = candidate AND (a.admin OR c.visibility = 'organization'
              OR (c.visibility = 'department' AND c.department_id = a.department_id)
              OR (c.visibility = 'private' AND c.owner_id = a.id))
          )
        $$
    """)
    op.execute("""
        CREATE FUNCTION mcp_guard.document_allowed(candidate uuid) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT EXISTS (
            SELECT FROM mcp_guard.actor() a, public.documents d
            WHERE a.it_access AND d.id = candidate AND d.archived_at IS NULL AND mcp_guard.collection_allowed(d.collection_id)
              AND (a.admin OR d.visibility = 'organization'
                OR (d.visibility = 'department' AND d.department_id = a.department_id)
                OR (d.visibility = 'private' AND (d.owner_id = a.id OR EXISTS (
                  SELECT FROM public.document_access_permissions g WHERE g.document_id = d.id AND g.user_id = a.id
                ))))
          )
        $$
    """)
    op.execute("""
        CREATE FUNCTION mcp_guard.version_allowed(candidate uuid) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT EXISTS (
            SELECT FROM public.documents d JOIN public.ingestion_jobs j ON j.version_id = d.current_version_id
            WHERE d.current_version_id = candidate AND j.state = 'ready' AND mcp_guard.document_allowed(d.id)
          )
        $$
    """)
    op.execute("""
        CREATE FUNCTION mcp_guard.incident_allowed(candidate uuid) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT EXISTS (
            SELECT FROM mcp_guard.actor() a, public.incidents t
            WHERE a.it_access AND t.id = candidate AND (a.admin OR t.department_id = a.department_id)
          )
        $$
    """)
    # Permission checks call these names through stored policies. Callers still need
    # schema USAGE to invoke them directly. The functions only return bound scope.
    for table, predicate in SCOPE.items():
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY mcp_application ON public.{table}
            USING (NOT (SELECT mcp_guard.worker_login())) WITH CHECK (NOT (SELECT mcp_guard.worker_login()))""")
        op.execute(f"CREATE POLICY mcp_scoped_read ON public.{table} FOR SELECT USING ({predicate})")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM mcp_guard.logins) THEN
            RAISE EXCEPTION 'Cannot remove MCP row security while a worker login is enrolled';
          END IF;
        END $$
    """)
    for table in SCOPE:
        op.execute(f"DROP POLICY mcp_scoped_read ON public.{table}")
        op.execute(f"DROP POLICY mcp_application ON public.{table}")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
    for function in ("version_allowed(uuid)", "document_allowed(uuid)", "collection_allowed(uuid)",
                     "incident_allowed(uuid)", "actor()", "worker_login()"):
        op.execute(f"DROP FUNCTION mcp_guard.{function}")
    op.execute("DROP TABLE mcp_guard.logins")
    op.execute("DROP SCHEMA mcp_guard")
