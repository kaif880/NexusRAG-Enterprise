from secrets import token_urlsafe
from warnings import warn

import pytest
from sqlalchemy.exc import OperationalError

from nexusrag import cli
from nexusrag.config.settings import Settings


@pytest.fixture
def interactive_cli(monkeypatch):
    def fail_if_connected(_url):
        pytest.fail("Input and configuration failures should stop before opening a database.")

    settings = Settings(
        _env_file=None, database_url="postgresql+psycopg://127.0.0.1:55432/unused",
        jwt_secret=None, environment="development",
    )
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(cli, "Database", fail_if_connected)
    monkeypatch.setattr(cli.sys, "argv", ["nexusrag.cli", "init-admin"])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)

    def set_input(email="admin@example.com", display_name="Test Admin", password=None):
        answers = iter([email, display_name])
        password = token_urlsafe(24) if password is None else password
        monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
        monkeypatch.setattr(cli, "getpass", lambda _prompt: password)

    return set_input


@pytest.mark.parametrize(
    ("field", "value", "diagnostic"),
    [
        ("email", "test-admin@nexusrag.local", "Enter a valid administrator email"),
        ("display_name", "  ", "Display name must contain 1 to 100 characters"),
        ("password", "", "Password must contain 12 to 128 characters"),
        ("password", "\ud800", "The password contains an incomplete Unicode character"),
    ],
)
def test_initializer_reports_the_invalid_field(interactive_cli, capsys, field, value, diagnostic):
    interactive_cli(**{field: value})
    assert cli.main() == 1
    assert capsys.readouterr().err.startswith(diagnostic)


def test_initializer_keeps_configuration_values_out_of_errors(interactive_cli, monkeypatch, capsys):
    sensitive = token_urlsafe(24)
    monkeypatch.setattr(cli, "Settings", lambda: Settings(_env_file=None, database_url=sensitive))

    assert cli.main() == 1
    output = capsys.readouterr().err
    assert "Invalid application configuration" in output
    assert sensitive not in output


def test_initializer_keeps_driver_details_out_of_errors(interactive_cli, monkeypatch, capsys):
    sensitive = token_urlsafe(24)

    def unavailable(_url):
        raise OperationalError(None, None, RuntimeError(sensitive))

    interactive_cli()
    monkeypatch.setattr(cli, "Database", unavailable)

    assert cli.main() == 1
    output = capsys.readouterr().err
    assert "PostgreSQL connection failed" in output
    assert sensitive not in output


def test_initializer_requires_a_non_echoing_terminal(interactive_cli, monkeypatch, capsys):
    def fallback(_prompt):
        warn(cli.GetPassWarning("Password input may be echoed."))

    interactive_cli()
    monkeypatch.setattr(cli, "getpass", fallback)

    assert cli.main() == 1
    assert capsys.readouterr().err == "A terminal with hidden password entry is required.\n"
