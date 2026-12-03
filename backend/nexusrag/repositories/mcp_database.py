"""Database privileges for the private MCP process."""

from psycopg import sql
from sqlalchemy import bindparam, text

READ_TABLES = (
    "roles", "user_roles", "document_collections", "documents", "document_access_permissions",
    "document_chunks", "embedding_passages", "incidents", "incident_events",
)
READ_COLUMNS = {
    "users": ("id", "department_id", "is_active"),
    "document_versions": ("id", "number"),
    "ingestion_jobs": ("version_id", "state"),
    "embedding_jobs": ("id", "version_id", "state", "model_id", "model_revision", "preprocessing_version", "dimension"),
}

_PRIVILEGES = text("""
    SELECT
        NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
        AND NOT EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member = r.oid)
        AND NOT has_database_privilege(current_database(), 'CREATE')
        AND NOT EXISTS (
            SELECT 1 FROM pg_namespace n WHERE n.nspname NOT LIKE 'pg_%'
              AND n.nspname != 'information_schema' AND has_schema_privilege(n.oid, 'CREATE')
        )
        AND NOT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'
              AND has_schema_privilege(n.oid, 'USAGE')
              AND CASE WHEN c.relkind IN ('r', 'p', 'v', 'm', 'f') THEN
                  (has_table_privilege(c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')
                   OR has_any_column_privilege(c.oid, 'INSERT,UPDATE,REFERENCES')
                   OR ((n.nspname <> 'public' OR c.relname NOT IN :tables)
                       AND has_any_column_privilege(c.oid, 'SELECT'))) ELSE false END
        )
        AND NOT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'
              AND has_schema_privilege(n.oid, 'USAGE')
              AND CASE WHEN c.relkind = 'S' THEN has_sequence_privilege(c.oid, 'USAGE,UPDATE,SELECT') ELSE false END
        )
        AND NOT EXISTS (
            SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'public' AND p.prosecdef AND has_function_privilege(p.oid, 'EXECUTE')
        )
    FROM pg_roles r WHERE r.rolname = current_user
""").bindparams(bindparam("tables", expanding=True))


def require_restricted_worker(connection) -> None:
    if connection.scalar(_PRIVILEGES, {"tables": (*READ_TABLES, *READ_COLUMNS)}) is not True:
        raise ValueError("The MCP database login has excessive privileges.")
    if not connection.scalar(text("SELECT mcp_guard.worker_login()")) or not all(
        connection.scalar(text("SELECT row_security_active(to_regclass(:relation))"), {"relation": f"public.{table}"})
        for table in (*READ_TABLES, *READ_COLUMNS)
    ):
        raise ValueError("The MCP database row policies are unavailable.")
    for table, columns in READ_COLUMNS.items():
        extra = connection.scalar(text("""
            SELECT EXISTS (
                SELECT FROM pg_attribute WHERE attrelid = to_regclass(:relation)
                AND attnum > 0 AND NOT attisdropped AND attname NOT IN :allowed
                AND has_column_privilege(attrelid, attnum, 'SELECT')
            )
        """).bindparams(bindparam("allowed", expanding=True)), {"relation": f"public.{table}", "allowed": columns})
        if extra:
            raise ValueError("The MCP database login has excessive column privileges.")


def bind_worker_scope(db, user_id, family_id) -> None:
    # Bound parameters keep the session capability out of pg_stat_activity query text.
    db.execute(text("""
        SELECT set_config('nexusrag.mcp_user', :actor, true), set_config('nexusrag.mcp_family', :family, true)
    """), {"actor": str(user_id), "family": str(family_id)})


def provision_worker(connection, username: str, password: str) -> None:
    """Create a fresh role on the target database using an administrative connection."""
    raw = connection.connection.driver_connection
    verifier = raw.pgconn.encrypt_password(password.encode(), username.encode(), b"scram-sha-256").decode()
    identifier = sql.Identifier(username)
    with raw.cursor() as cursor:
        cursor.execute(sql.SQL(
            "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS "
            "CONNECTION LIMIT 4 PASSWORD {}"
        ).format(identifier, sql.Literal(verifier)))
        cursor.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(identifier))
        cursor.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(raw.info.dbname), identifier,
        ))
        cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(identifier))
    enroll_worker(connection, username)


def enroll_worker(connection, username: str) -> None:
    """Replace the previous broad worker grants atomically on the target database."""
    raw = connection.connection.driver_connection
    identifier = sql.Identifier(username)
    with raw.cursor() as cursor:
        cursor.execute(sql.SQL("REVOKE SELECT (family_id, user_id, revoked_at, expires_at) "
                               "ON public.refresh_sessions FROM {}").format(identifier))
        cursor.execute(sql.SQL("REVOKE SELECT (display_name) ON public.users FROM {}").format(identifier))
        cursor.execute(sql.SQL("REVOKE SELECT ON public.document_versions, public.ingestion_jobs, "
                               "public.embedding_jobs FROM {}").format(identifier))
        cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA mcp_guard TO {}").format(identifier))
        cursor.execute("INSERT INTO mcp_guard.logins (role_name) VALUES (%s)", (username,))
        cursor.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(
            sql.SQL(", ").join(sql.Identifier("public", table) for table in READ_TABLES), identifier,
        ))
        for table, columns in READ_COLUMNS.items():
            cursor.execute(sql.SQL("GRANT SELECT ({}) ON {} TO {}").format(
                sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier("public", table), identifier,
            ))


def unenroll_worker(connection, username: str) -> None:
    connection.execute(text("DELETE FROM mcp_guard.logins WHERE role_name = :name"), {"name": username})
