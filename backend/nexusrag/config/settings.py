from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_NAME = "nexusrag-api"
API_VERSION = "0.1.0"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NEXUSRAG_",
        env_file=ENV_FILE,
        frozen=True,
        hide_input_in_errors=True,
    )

    cors_origins: tuple[AnyHttpUrl, ...] = (AnyHttpUrl("http://127.0.0.1:5173"),)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    expose_docs: bool = True

    @field_validator("cors_origins")
    @classmethod
    def require_origins(cls, origins: tuple[AnyHttpUrl, ...]) -> tuple[AnyHttpUrl, ...]:
        for origin in origins:
            if (
                "*" in str(origin)
                or origin.path not in (None, "/")
                or origin.username is not None
                or origin.password is not None
                or origin.query is not None
                or origin.fragment is not None
            ):
                raise ValueError("Each CORS entry must be an explicit HTTP(S) origin.")
        return origins
