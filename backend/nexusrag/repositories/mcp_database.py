"""Database privileges for the private MCP process."""

from psycopg import sql
from sqlalchemy import bindparam, text

READ_TABLES = (
    "roles", "user_roles", "document_collections", "documents", "document_access_permissions", "document_versions",
    "document_chunks", "ingestion_jobs", "embedding_jobs", "embedding_passages", "incidents", "incident_events",
)
READ_COLUMNS = {
    "users": ("id", "display_name", "department_id", "is_active"),
    "refresh_sessions": ("family_id", "user_id", "revoked_at", "expires_at"),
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
            WHERE n.nspname = 'public' AND CASE WHEN c.relkind IN ('r', 'p', 'v', 'm', 'f') THEN
                  (has_table_privilege(c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')
                   OR has_any_column_privilege(c.oid, 'INSERT,UPDATE,REFERENCES')
                   OR (c.relname NOT IN :tables AND has_any_column_privilege(c.oid, 'SELECT'))) ELSE false END
        )
        AND NOT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND CASE WHEN c.relkind = 'S' THEN has_sequence_privilege(c.oid, 'USAGE,UPDATE,SELECT') ELSE false END
        )
        AND NOT EXISTS (
            SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'public' AND p.prosecdef AND has_function_privilege(p.oid, 'EXECUTE')
        )
        AND NOT EXISTS (
            SELECT 1 FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
              JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND a.attnum > 0 AND NOT a.attisdropped
              AND CASE WHEN (c.relname = 'users' AND a.attname NOT IN :user_columns)
                             OR (c.relname = 'refresh_sessions' AND a.attname NOT IN :session_columns)
                       THEN has_column_privilege(c.oid, a.attnum, 'SELECT') ELSE false END
        )
    FROM pg_roles r WHERE r.rolname = current_user
""").bindparams(*(bindparam(name, expanding=True) for name in ("tables", "user_columns", "session_columns")))


def require_restricted_worker(connection) -> None:
    if connection.scalar(_PRIVILEGES, {
        "tables": (*READ_TABLES, *READ_COLUMNS),
        "user_columns": READ_COLUMNS["users"], "session_columns": READ_COLUMNS["refresh_sessions"],
    }) is not True:
        raise ValueError("The MCP database login has excessive privileges.")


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
        cursor.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(
            sql.SQL(", ").join(sql.Identifier("public", table) for table in READ_TABLES), identifier,
        ))
        for table, columns in READ_COLUMNS.items():
            cursor.execute(sql.SQL("GRANT SELECT ({}) ON {} TO {}").format(
                sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier("public", table), identifier,
            ))
