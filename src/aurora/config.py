"""Compatibility re-exports for Wave 0 configuration module."""

from aurora.infrastructure.config import (
    VALID_PROVIDERS as PROVIDERS_VALIDOS,
    Config,
    load_config as carregar_config,
)

__all__ = ["Config", "PROVIDERS_VALIDOS", "carregar_config"]
