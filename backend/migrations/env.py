from alembic import context

from nexusrag.config.settings import Settings
from nexusrag.models import approvals, documents, embeddings, incidents  # noqa: F401
from nexusrag.models.identity import Base
from nexusrag.repositories.database import Database


def migrate(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_server_default=True)
    with context.begin_transaction():
        context.run_migrations()


def main() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:
        migrate(connection)
        return

    url = Settings().db_url()
    if url is None:
        raise RuntimeError("Set NEXUSRAG_DATABASE_URL before applying migrations.")
    if context.is_offline_mode():
        context.configure(
            dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    database = Database(url)
    try:
        with database.engine.connect() as connection:
            migrate(connection)
    finally:
        database.close()


main()
