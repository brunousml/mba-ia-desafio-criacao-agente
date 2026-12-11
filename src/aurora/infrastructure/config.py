"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from dotenv import load_dotenv

from aurora.infrastructure.i18n.loader import DEFAULT_LOCALE, SUPPORTED_LOCALES


class LlmProvider(StrEnum):
    """Supported LLM backend providers."""

    GEMINI = "gemini"
    OLLAMA = "ollama"


VALID_PROVIDERS: frozenset[str] = frozenset(provider.value for provider in LlmProvider)


@dataclass(frozen=True)
class Config:
    """Immutable application configuration."""

    llm_provider: str = LlmProvider.GEMINI
    google_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite-preview"
    ollama_model: str = "qwen3.8:27b-mlx"
    ollama_api_base: str = "http://localhost:11434"
    condominium_db: Path = Path("var/condominium.db")
    sessions_db: Path = Path("var/sessions.db")
    aurora_host: str = "127.0.0.1"
    aurora_locale: str = DEFAULT_LOCALE


def _env(name: str, default: str) -> str:
    """Read an environment variable; missing or blank falls back to default."""
    return os.environ.get(name, "").strip() or default


def load_config(*, dotenv_path: str | Path | None = None) -> Config:
    """Load and validate configuration from environment variables (after load_dotenv)."""
    load_dotenv(dotenv_path=dotenv_path)

    llm_provider = _env("LLM_PROVIDER", LlmProvider.GEMINI).lower()
    google_api_key = _env("GOOGLE_API_KEY", "")
    gemini_model = _env("GEMINI_MODEL", "gemini-3.1-flash-lite-preview")
    ollama_model = _env("OLLAMA_MODEL", "qwen3.8:27b-mlx")
    ollama_api_base = _env("OLLAMA_API_BASE", "http://localhost:11434")
    condominium_db = Path(_env("CONDOMINIUM_DB", "var/condominium.db"))
    sessions_db = Path(_env("SESSIONS_DB", "var/sessions.db"))
    aurora_host = _env("AURORA_HOST", "127.0.0.1")
    aurora_locale = _env("AURORA_LOCALE", DEFAULT_LOCALE)

    if llm_provider not in VALID_PROVIDERS:
        raise ValueError(
            f"Invalid LLM_PROVIDER: {llm_provider!r}. Accepted values: {sorted(VALID_PROVIDERS)}."
        )

    if aurora_locale not in SUPPORTED_LOCALES:
        raise ValueError(
            f"Invalid AURORA_LOCALE: {aurora_locale!r}. "
            f"Accepted values: {sorted(SUPPORTED_LOCALES)}."
        )

    if llm_provider == LlmProvider.GEMINI and not google_api_key:
        raise ValueError(
            f"GOOGLE_API_KEY is required when LLM_PROVIDER='{LlmProvider.GEMINI}'. "
            "Set it in the .env file."
        )

    return Config(
        llm_provider=llm_provider,
        google_api_key=google_api_key,
        gemini_model=gemini_model,
        ollama_model=ollama_model,
        ollama_api_base=ollama_api_base,
        condominium_db=condominium_db,
        sessions_db=sessions_db,
        aurora_host=aurora_host,
        aurora_locale=aurora_locale,
    )
