\set ON_ERROR_STOP on
\set app_password `cat /run/secrets/bootstrap_database_password`
CREATE ROLE nexusrag_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
ALTER DATABASE nexusrag OWNER TO nexusrag_app;
REVOKE CONNECT, TEMPORARY ON DATABASE nexusrag FROM PUBLIC;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
\unset app_password
