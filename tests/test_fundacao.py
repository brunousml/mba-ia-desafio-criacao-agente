"""Testes unitários da Onda 0 (Fundação: config e modelo)."""

from __future__ import annotations

import pytest
from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm

from aurora.config import Config, carregar_config
from aurora.modelo import criar_modelo

pytestmark = pytest.mark.unit


def test_config_gemini_sem_chave_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
        carregar_config(dotenv_path="/dev/null")


def test_config_provider_invalido_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ValueError, match="LLM_PROVIDER inválido"):
        carregar_config(dotenv_path="/dev/null")


def test_config_ollama_sem_google_key_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    cfg = carregar_config(dotenv_path="/dev/null")
    assert cfg.llm_provider == "ollama"
    assert cfg.ollama_model == "qwen3.8:27b-mlx"


def test_config_variaveis_vazias_usam_padrao(monkeypatch: pytest.MonkeyPatch) -> None:
    """`.env` copiado de `.env.example` tem variáveis presentes porém vazias."""
    for nome in (
        "LLM_PROVIDER",
        "GEMINI_MODEL",
        "OLLAMA_MODEL",
        "OLLAMA_API_BASE",
        "CONDOMINIO_DB",
        "SESSOES_DB",
    ):
        monkeypatch.setenv(nome, "")
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    cfg = carregar_config(dotenv_path="/dev/null")
    assert cfg.llm_provider == "gemini"
    assert cfg.gemini_model == "gemini-3.1-flash-lite-preview"
    assert str(cfg.condominio_db) == "var/condominio.db"


def test_criar_modelo_gemini() -> None:
    cfg = Config(
        llm_provider="gemini",
        google_api_key="fake-key",
        gemini_model="gemini-3.1-flash-lite-preview",
    )
    modelo = criar_modelo(cfg)
    assert isinstance(modelo, Gemini)
    assert modelo.model == "gemini-3.1-flash-lite-preview"
    assert modelo.retry_options is not None
    assert modelo.retry_options.attempts == 4


def test_criar_modelo_ollama() -> None:
    cfg = Config(
        llm_provider="ollama",
        ollama_model="qwen3.8:27b-mlx",
        ollama_api_base="http://localhost:11434",
    )
    modelo = criar_modelo(cfg)
    assert isinstance(modelo, LiteLlm)
    assert modelo.model == "ollama_chat/qwen3.8:27b-mlx"
