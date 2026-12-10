"""Wave 0 unit tests (foundation: configuration and model factory)."""

from __future__ import annotations

import pytest
from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm

from aurora.infrastructure.config import Config, load_config
from aurora.infrastructure.llm.factory import create_model

pytestmark = pytest.mark.unit


def test_config_gemini_without_key_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
        load_config(dotenv_path="/dev/null")


def test_config_invalid_provider_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ValueError, match="Invalid LLM_PROVIDER"):
        load_config(dotenv_path="/dev/null")


def test_config_ollama_without_google_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    cfg = load_config(dotenv_path="/dev/null")
    assert cfg.llm_provider == "ollama"
    assert cfg.ollama_model == "qwen3.8:27b-mlx"


def test_config_empty_variables_use_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """A `.env` copied from `.env.example` has variables present but empty."""
    for name in (
        "LLM_PROVIDER",
        "GEMINI_MODEL",
        "OLLAMA_MODEL",
        "OLLAMA_API_BASE",
        "CONDOMINIUM_DB",
        "SESSIONS_DB",
        "AURORA_LOCALE",
    ):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    cfg = load_config(dotenv_path="/dev/null")
    assert cfg.llm_provider == "gemini"
    assert cfg.gemini_model == "gemini-3.1-flash-lite-preview"
    assert str(cfg.condominium_db) == "var/condominium.db"
    assert cfg.aurora_locale == "pt-BR"


def test_config_invalid_locale_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("AURORA_LOCALE", "en-US")
    with pytest.raises(ValueError, match="Invalid AURORA_LOCALE"):
        load_config(dotenv_path="/dev/null")


def test_create_model_gemini() -> None:
    cfg = Config(
        llm_provider="gemini",
        google_api_key="fake-key",
        gemini_model="gemini-3.1-flash-lite-preview",
    )
    model = create_model(cfg)
    assert isinstance(model, Gemini)
    assert model.model == "gemini-3.1-flash-lite-preview"
    assert model.retry_options is not None
    assert model.retry_options.attempts == 4


def test_create_model_ollama() -> None:
    cfg = Config(
        llm_provider="ollama",
        ollama_model="qwen3.8:27b-mlx",
        ollama_api_base="http://localhost:11434",
    )
    model = create_model(cfg)
    assert isinstance(model, LiteLlm)
    assert model.model == "ollama_chat/qwen3.8:27b-mlx"
