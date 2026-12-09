"""Fábrica de modelos LLM (Gemini ou Ollama via LiteLlm)."""

from __future__ import annotations

import os
from typing import Any

from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm
from google.genai import types

from aurora.config import Config

RETRY_OPTIONS_PADRAO = types.HttpRetryOptions(
    attempts=4,
    initial_delay=1.0,
    max_delay=30.0,
)


def criar_modelo(cfg: Config) -> Any:
    """Cria a instância do modelo conforme o provider configurado."""
    if cfg.llm_provider == "gemini":
        os.environ.setdefault("GOOGLE_API_KEY", cfg.google_api_key)
        return Gemini(
            model=cfg.gemini_model,
            retry_options=RETRY_OPTIONS_PADRAO,
        )

    os.environ["OLLAMA_API_BASE"] = cfg.ollama_api_base
    return LiteLlm(model=f"ollama_chat/{cfg.ollama_model}")
