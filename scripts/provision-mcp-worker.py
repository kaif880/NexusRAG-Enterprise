"""Provision the configured MCP login with a separate administrative connection."""

import argparse
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from nexusrag.config.settings import Settings
from nexusrag.repositories.mcp_database import enroll_worker, provision_worker, require_restricted_worker


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upgrade-existing", action="store_true",
                        help="Upgrade the Phase 9 database and enroll its existing login in the same transaction.")
    options = parser.parse_args()
    worker = Settings().worker_db_url()
    if worker is None:
        raise ValueError("A worker login must be configured first.")
    admin_file = os.environ.get("NEXUSRAG_MCP_PROVISION_URL_FILE")
    admin = make_url(Path(admin_file).read_text(encoding="utf-8").strip() if admin_file
                     else os.environ["NEXUSRAG_MCP_PROVISION_URL"])
    if (
        admin.drivername != "postgresql+psycopg" or admin.query
        or (admin.host, admin.port or 5432, admin.database) != (worker.host, worker.port or 5432, worker.database)
    ):
        raise ValueError("Provisioning must use the same loopback database.")
    owner_engine = create_engine(admin, hide_parameters=True)
    worker_engine = create_engine(worker, hide_parameters=True)
    try:
        with owner_engine.begin() as db:
            if options.upgrade_existing:
                if db.scalar(text("SELECT version_num FROM alembic_version")) != "20261203_0007":
                    raise ValueError("The existing login upgrade requires the Phase 9 schema.")
                db.execute(text("SET LOCAL lock_timeout = '5s'"))
                backend = Path(__file__).resolve().parents[1] / "backend"
                config = Config(str(backend / "alembic.ini"))
                config.set_main_option("script_location", str(backend / "migrations"))
                config.attributes["connection"] = db
                command.upgrade(config, "20261204_0008")
                enroll_worker(db, worker.username)
            else:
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
