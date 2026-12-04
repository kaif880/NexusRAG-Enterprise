"""Create a fresh protected secret directory. Existing paths are refused."""

import argparse
import os
from pathlib import Path
from secrets import token_urlsafe


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    path = parser.parse_args().directory
    path.mkdir(mode=0o700)
    app_password = token_urlsafe(32)
    admin_password = token_urlsafe(32)
    mcp_password = token_urlsafe(32)
    base = "127.0.0.1:5432/nexusrag"
    files = {
        "postgres_password": admin_password,
        "bootstrap_database_password": app_password,
        "nexusrag_database_url": f"postgresql+psycopg://nexusrag_app:{app_password}@{base}",
        "nexusrag_mcp_database_url": f"postgresql+psycopg://nexusrag_mcp:{mcp_password}@{base}",
        "mcp_provision_url": f"postgresql+psycopg://postgres:{admin_password}@{base}",
        "nexusrag_jwt_secret": token_urlsafe(48),
    }
    # Bind-mounted files need to be readable by the distinct container UIDs.
    # The host directory is owner-only and is never mounted wholesale.
    for name, value in files.items():
        descriptor = os.open(path / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
        with os.fdopen(descriptor, "w", encoding="ascii") as stream:
            stream.write(value + "\n")
    print("Created fresh deployment secret files.")


if __name__ == "__main__":
    main()
