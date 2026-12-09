"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

VALID_PROVIDERS = frozenset({"gemini", "ollama"})


@dataclass(frozen=True)
class Config:
    """Immutable application configuration."""

    llm_provider: str = "gemini"
    google_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite-preview"
    ollama_model: str = "qwen3.8:27b-mlx"
    ollama_api_base: str = "http://localhost:11434"
    condominio_db: Path = Path("var/condominio.db")
    sessoes_db: Path = Path("var/sessoes.db")
    aurora_host: str = "127.0.0.1"


def _env(name: str, default: str) -> str:
    """Read an environment variable; missing or blank falls back to default."""
    return os.environ.get(name, "").strip() or default


def load_config(*, dotenv_path: str | Path | None = None) -> Config:
    """Load and validate configuration from environment variables (after load_dotenv)."""
    load_dotenv(dotenv_path=dotenv_path)

    llm_provider = _env("LLM_PROVIDER", "gemini").lower()
    google_api_key = _env("GOOGLE_API_KEY", "")
    gemini_model = _env("GEMINI_MODEL", "gemini-3.1-flash-lite-preview")
    ollama_model = _env("OLLAMA_MODEL", "qwen3.8:27b-mlx")
    ollama_api_base = _env("OLLAMA_API_BASE", "http://localhost:11434")
    condominio_db = Path(_env("CONDOMINIO_DB", "var/condominio.db"))
    sessoes_db = Path(_env("SESSOES_DB", "var/sessoes.db"))
    aurora_host = _env("AURORA_HOST", "127.0.0.1")

    if llm_provider not in VALID_PROVIDERS:
        raise ValueError(
            f"LLM_PROVIDER inválido: {llm_provider!r}. Valores aceitos: {sorted(VALID_PROVIDERS)}."
        )

    if llm_provider == "gemini" and not google_api_key:
        raise ValueError(
            "GOOGLE_API_KEY é obrigatória quando LLM_PROVIDER='gemini'. "
            "Configure a variável no arquivo .env."
        )

    return Config(
        llm_provider=llm_provider,
        google_api_key=google_api_key,
        gemini_model=gemini_model,
        ollama_model=ollama_model,
        ollama_api_base=ollama_api_base,
        condominio_db=condominio_db,
        sessoes_db=sessoes_db,
        aurora_host=aurora_host,
    )
