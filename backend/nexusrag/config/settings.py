import re
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

SERVICE_NAME = "nexusrag-api"
API_VERSION = "0.1.0"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
WORKSPACE = ENV_FILE.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NEXUSRAG_",
        env_file=ENV_FILE,
        secrets_dir="/run/secrets" if Path("/run/secrets").is_dir() else None,
        frozen=True,
        hide_input_in_errors=True,
    )

    cors_origins: tuple[AnyHttpUrl, ...] = (AnyHttpUrl("http://127.0.0.1:5173"),)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    expose_docs: bool = True
    environment: Literal["development", "production"] = "development"
    database_url: SecretStr | None = None
    mcp_database_url: SecretStr | None = None
    jwt_secret: SecretStr | None = None
    access_ttl_seconds: int = Field(default=300, ge=1, le=900)
    session_ttl_seconds: int = Field(default=604800, ge=60, le=2592000)
    document_storage_dir: Path = WORKSPACE / ".local" / "document-storage"
    document_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=25 * 1024 * 1024)
    document_batch_limit: int = Field(default=5, ge=1, le=10)
    document_chunk_size: int = Field(default=900, ge=200, le=4000)
    document_chunk_overlap: int = Field(default=150, ge=0, le=2000)
    document_parse_seconds: int = Field(default=25, ge=1, le=120)
    document_max_attempts: int = Field(default=3, ge=1, le=10)
    embeddings_enabled: bool = False
    embedding_cache_dir: Path = WORKSPACE / ".local" / "models"
    embedding_batch_size: int = Field(default=16, ge=1, le=64)
    embedding_threads: int = Field(default=2, ge=1, le=8)
    embedding_max_attempts: int = Field(default=3, ge=1, le=10)
    semantic_max_top_k: int = Field(default=20, ge=5, le=50)
    answer_provider: Literal["disabled", "ollama"] = "disabled"
    answer_ollama_origin: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:11434")
    answer_model: str | None = None
    answer_timeout_seconds: int = Field(default=60, ge=1, le=180)
    answer_context_tokens: int = Field(default=2048, ge=1024, le=4096)
    answer_keep_alive_seconds: int = Field(default=0, ge=0, le=60)
    agent_timeout_seconds: int = Field(default=185, ge=1, le=200)
    ai_requests_per_minute: int = Field(default=20, ge=1, le=120)
    ai_concurrent_requests: int = Field(default=2, ge=1, le=4)
    ai_max_prompt_bytes: int = Field(default=16000, ge=1000, le=32000)
    ai_generation_enabled: bool = True
    ai_investigations_enabled: bool = True
    mcp_frame_bytes: int = Field(default=65536, ge=8192, le=65536)
    mcp_cpu_seconds: int = Field(default=90, ge=15, le=180)
    mcp_memory_mib: int = Field(default=768, ge=256, le=1536)
    metrics_retention_seconds: int = Field(default=3600, ge=60, le=86400)
    metrics_sample_limit: int = Field(default=4096, ge=100, le=10000)

    @field_validator("answer_ollama_origin")
    @classmethod
    def require_loopback_ollama(cls, origin: AnyHttpUrl) -> AnyHttpUrl:
        if (
            origin.scheme != "http" or origin.host not in {"127.0.0.1", "[::1]"}
            or origin.path not in (None, "/") or origin.username is not None or origin.password is not None
            or origin.query is not None or origin.fragment is not None
        ):
            raise ValueError("Ollama must use a numeric HTTP loopback origin.")
        return origin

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

    @model_validator(mode="after")
    def validate_services(self) -> "Settings":
        self.db_url()
        self.worker_db_url()
        if self.answer_provider == "ollama" and (
            not self.answer_model or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,99}", self.answer_model)
            or "cloud" in self.answer_model.lower()
        ):
            raise ValueError("Configure a locally installed Ollama model tag.")
        if self.document_chunk_overlap > self.document_chunk_size // 2:
            raise ValueError("Document chunk overlap must be at most half the chunk size.")
        if not self.document_storage_dir.resolve().is_relative_to(WORKSPACE / ".local"):
            raise ValueError("Document storage must resolve inside the workspace .local directory.")
        if not self.embedding_cache_dir.resolve().is_relative_to(WORKSPACE / ".local"):
            raise ValueError("Embedding model cache must resolve inside the workspace .local directory.")
        if self.jwt_secret is not None and len(self.jwt_secret.get_secret_value().encode()) < 32:
            raise ValueError("NEXUSRAG_JWT_SECRET must contain at least 32 bytes.")
        if self.environment == "production" and not self.auth_enabled:
            raise ValueError("Production requires a database URL and JWT signing key.")
        if self.auth_enabled and not self.cors_origins:
            raise ValueError("Authentication requires an explicit frontend origin.")
        if self.environment == "production" and any(origin.scheme != "https" for origin in self.cors_origins):
            raise ValueError("Production frontend origins must use HTTPS.")
        if self.auth_enabled and not self.secure_cookies and any(
            origin.host not in {"127.0.0.1", "localhost", "[::1]"} for origin in self.cors_origins
        ):
            raise ValueError("Development authentication requires loopback frontend origins.")
        return self

    def db_url(self) -> URL | None:
        if self.database_url is None:
            return None
        try:
            url = make_url(self.database_url.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("NEXUSRAG_DATABASE_URL must be a PostgreSQL URL.") from None
        if url.drivername != "postgresql+psycopg" or not url.database or not url.host:
            raise ValueError("Use postgresql+psycopg with a database name and host.")
        return url

    def worker_db_url(self) -> URL | None:
        if self.mcp_database_url is None:
            return None
        try:
            worker = make_url(self.mcp_database_url.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("Configure a separate loopback PostgreSQL MCP login.") from None
        primary = self.db_url()
        if (
            primary is None or worker.drivername != "postgresql+psycopg"
            or worker.host not in {"127.0.0.1", "::1"} or worker.query or not worker.username or not worker.password
            or worker.username == primary.username
            or (worker.host, worker.port or 5432, worker.database)
            != (primary.host, primary.port or 5432, primary.database)
        ):
            raise ValueError("Configure a separate loopback PostgreSQL MCP login for the same database.")
        return worker

    @property
    def auth_enabled(self) -> bool:
        return self.database_url is not None and self.jwt_secret is not None

    @property
    def secure_cookies(self) -> bool:
        return self.environment == "production"

    @property
    def cookie_name(self) -> str:
        return "__Secure-nexusrag_refresh" if self.secure_cookies else "nexusrag_refresh"

    @property
    def frontend_origins(self) -> list[str]:
        return [str(origin).removesuffix("/") for origin in self.cors_origins]

    def signing_key(self) -> str:
        if self.jwt_secret is None:
            raise RuntimeError("JWT signing key is unavailable.")
        return self.jwt_secret.get_secret_value()
