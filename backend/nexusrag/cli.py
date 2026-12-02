import argparse
import sys
from getpass import GetPassWarning, getpass
from uuid import uuid4
from warnings import catch_warnings, simplefilter

from pydantic import ValidationError
from pydantic_settings import SettingsError
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError, TimeoutError
from sqlalchemy.orm import Session

from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.repositories.database import Database
from nexusrag.schemas.identity import UserCreate
from nexusrag.security.permissions import RoleCode
from nexusrag.services.audit import record_event
from nexusrag.services.identity import active_admin_count, create_user, lock_admin_changes


def initialize_admin(db: Session, body: UserCreate) -> None:
    lock_admin_changes(db)
    if active_admin_count(db):
        raise ApiError(409, "admin_exists", "An active administrator already exists.")
    user = create_user(db, body, RoleCode.ADMIN)
    record_event(db, uuid4(), "administrator_initialized", "success", target_id=user.id)
    db.commit()


def fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def console_password(value: str) -> str:
    # Windows getpass can return the two UTF-16 units of a supplementary character separately.
    return value.encode("utf-16-le", errors="surrogatepass").decode("utf-16-le")


def report_input_errors(error: ValidationError) -> int:
    messages = {
        "email": "Enter a valid administrator email with a standard domain, such as admin@example.com. The validator rejects local domains such as .local.",
        "display_name": "Display name must contain 1 to 100 characters after trimming whitespace.",
        "password": "Password must contain 12 to 128 characters.",
    }
    fields = {item["loc"][0] for item in error.errors(include_input=False, include_context=False) if item["loc"]}
    reported = [message for field, message in messages.items() if field in fields]
    return fail("\n".join(reported) or "Administrator account details failed validation.")


def database_message(error: SQLAlchemyError) -> str:
    original = getattr(error, "orig", None)
    sqlstate = getattr(original, "sqlstate", None)
    if sqlstate in {"3F000", "42P01", "42703"}:
        return "The identity schema is missing or outdated. Apply the Alembic migrations to the configured database."
    if sqlstate == "42501":
        return "The configured PostgreSQL role lacks the required database privileges."
    if sqlstate == "23505" and getattr(getattr(original, "diag", None), "constraint_name", None) == "users_email_key":
        return "An account with that email already exists. Enter a different administrator email."
    if isinstance(error, (InterfaceError, OperationalError, TimeoutError)):
        return "PostgreSQL connection failed. Check the server, port, and application credentials in NEXUSRAG_DATABASE_URL."
    return "The database could not save the administrator. Check the application schema and database health."


def main() -> int:
    parser = argparse.ArgumentParser(description="NexusRAG local administration.")
    parser.add_argument("command", choices=["init-admin"])
    parser.parse_args()

    if not sys.stdin.isatty():
        return fail("Run this command in an interactive terminal.")

    try:
        url = Settings().db_url()
    except (SettingsError, ValueError):
        return fail("Invalid application configuration. Check NEXUSRAG_DATABASE_URL and other NEXUSRAG_* settings in backend/.env or the terminal environment.")
    if url is None:
        return fail("Set NEXUSRAG_DATABASE_URL and run Alembic first.")

    database = None
    try:
        email = input("Administrator email: ")
        name = input("Administrator display name: ")
        with catch_warnings():
            simplefilter("error", GetPassWarning)
            password = getpass("Password (12 to 128 characters): ")
            confirmation = getpass("Confirm password: ")
        try:
            password = console_password(password)
            confirmation = console_password(confirmation)
        except UnicodeError:
            return fail("The password contains an incomplete Unicode character. Re-enter and confirm the password.")
        if password != confirmation:
            return fail("Passwords do not match.")
        try:
            body = UserCreate(email=email, display_name=name, password=password)
        except ValidationError as exc:
            return report_input_errors(exc)
        database = Database(url)
        with database.sessions() as db:
            initialize_admin(db, body)
        print("Administrator initialized.")
        return 0
    except ApiError as exc:
        return fail(exc.message)
    except SQLAlchemyError as exc:
        return fail(database_message(exc))
    except (EOFError, KeyboardInterrupt):
        return fail("Administrator initialization cancelled.")
    except GetPassWarning:
        return fail("A terminal with hidden password entry is required.")
    finally:
        if database is not None:
            database.close()


if __name__ == "__main__":
    raise SystemExit(main())
