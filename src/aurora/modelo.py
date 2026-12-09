"""Compatibility re-exports for Wave 0 LLM factory module."""

from aurora.infrastructure.llm.factory import (
    DEFAULT_RETRY_OPTIONS as RETRY_OPTIONS_PADRAO,
    create_model as criar_modelo,
)

__all__ = ["RETRY_OPTIONS_PADRAO", "criar_modelo"]
