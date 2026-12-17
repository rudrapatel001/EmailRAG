"""Application configuration and runtime validation."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


class ConfigError(RuntimeError):
    """Raised when required configuration values are missing or invalid."""


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings for the backend."""

    nvidia_api_key: str
    embedding_model: str
    flask_host: str
    flask_port: int
    database_path: Path
    chroma_path: Path
    max_emails: int
    max_query_chunks: int
    frontend_origin: str


def _get_required_str(name: str, default: str | None = None) -> str:
    raw = os.getenv(name, default)
    if raw is None or not raw.strip():
        raise ConfigError(f"Missing required environment variable: {name}")
    return raw.strip()


def _get_positive_int(name: str, default: int, upper_bound: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        value = default
    else:
        try:
            value = int(raw.strip())
        except ValueError as exc:
            raise ConfigError(
                f"Environment variable {name} must be an integer, got {raw!r}."
            ) from exc

    if value < 1 or value > upper_bound:
        raise ConfigError(
            f"Environment variable {name} must be between 1 and {upper_bound}, got {value}."
        )
    return value


def load_settings(env_file: str | Path | None = None) -> Settings:
    """Load and validate environment variables."""
    if env_file is not None:
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        load_dotenv(override=False)

    embedding_model = _get_required_str(
        "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
    )
    flask_host = _get_required_str("FLASK_HOST", "127.0.0.1")
    flask_port = _get_positive_int("FLASK_PORT", default=5000, upper_bound=65535)
    database_path = Path(_get_required_str("DATABASE_PATH", "./data/emails.db"))
    chroma_path = Path(_get_required_str("CHROMA_PATH", "./data/chroma_db"))
    max_emails = _get_positive_int("MAX_EMAILS", default=200, upper_bound=5000)
    max_query_chunks = _get_positive_int("MAX_QUERY_CHUNKS", default=6, upper_bound=50)
    frontend_origin = _get_required_str("FRONTEND_ORIGIN", "http://localhost:3000")
    nvidia_api_key = os.getenv("NVIDIA_API_KEY", "").strip()

    if not frontend_origin.startswith(("http://", "https://")):
        raise ConfigError(
            "Environment variable FRONTEND_ORIGIN must start with http:// or https://."
        )

    return Settings(
        nvidia_api_key=nvidia_api_key,
        embedding_model=embedding_model,
        flask_host=flask_host,
        flask_port=flask_port,
        database_path=database_path,
        chroma_path=chroma_path,
        max_emails=max_emails,
        max_query_chunks=max_query_chunks,
        frontend_origin=frontend_origin,
    )
