"""Provision the configured MCP login with a separate administrative connection."""

import os
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from nexusrag.config.settings import Settings
from nexusrag.repositories.mcp_database import provision_worker, require_restricted_worker


def main() -> None:
    worker = Settings().worker_db_url()
    if worker is None:
        raise ValueError("A worker login must be configured first.")
    admin = make_url(os.environ["NEXUSRAG_MCP_PROVISION_URL"])
    if (
        admin.drivername != "postgresql+psycopg" or admin.query
        or (admin.host, admin.port or 5432, admin.database) != (worker.host, worker.port or 5432, worker.database)
    ):
        raise ValueError("Provisioning must use the same loopback database.")
    owner_engine = create_engine(admin, hide_parameters=True)
    worker_engine = create_engine(worker, hide_parameters=True)
    try:
        with owner_engine.begin() as db:
            provision_worker(db, worker.username, worker.password)
        with worker_engine.connect() as db:
            require_restricted_worker(db)
    finally:
        owner_engine.dispose()
        worker_engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("MCP provisioning failed. Check the target database, privileges, and whether the role exists.") from None
    print("Restricted MCP database login verified.")
