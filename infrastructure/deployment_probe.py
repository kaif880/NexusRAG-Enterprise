"""Small container health probe. Print only a generic failure."""

import sys
from pathlib import Path
from urllib.request import urlopen

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from nexusrag.config.settings import Settings


def main() -> None:
    mode = sys.argv[1]
    settings = Settings()
    url = settings.db_url()
    if url is None or mode == "api" and not settings.auth_enabled:
        raise ValueError("Required deployment configuration is missing.")
    if mode == "api":
        with urlopen("http://127.0.0.1:8000/ready", timeout=3) as response:
            if response.status != 200:
                raise ValueError("API readiness failed.")
    config = Config("alembic.ini")
    expected = ScriptDirectory.from_config(config).get_current_head()
    engine = create_engine(url, connect_args={"connect_timeout": 3}, hide_parameters=True)
    try:
        with engine.connect() as db:
            if db.execute(text("SELECT version_num FROM alembic_version")).scalar_one() != expected:
                raise ValueError("Apply the current schema revision.")
        if mode == "embeddings":
            from nexusrag.embeddings.cache import cached, model_directory

            if not settings.embeddings_enabled or not cached(model_directory(settings)):
                raise ValueError("The existing model cache is required.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Deployment health check failed.") from None
