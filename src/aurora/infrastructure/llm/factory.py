"""LLM model factory supporting Gemini (AI Studio) and Ollama via LiteLlm."""

from __future__ import annotations

import os
from typing import Any

from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm
from google.genai import types

from aurora.infrastructure.config import Config, LlmProvider

DEFAULT_RETRY_OPTIONS = types.HttpRetryOptions(
    attempts=4,
    initial_delay=1.0,
    max_delay=30.0,
)


def create_model(cfg: Config) -> Any:
    """Create the configured LLM model instance."""
    if cfg.llm_provider == LlmProvider.GEMINI:
        os.environ.setdefault("GOOGLE_API_KEY", cfg.google_api_key)
        return Gemini(
            model=cfg.gemini_model,
            retry_options=DEFAULT_RETRY_OPTIONS,
        )

    os.environ["OLLAMA_API_BASE"] = cfg.ollama_api_base
    return LiteLlm(model=f"ollama_chat/{cfg.ollama_model}")
