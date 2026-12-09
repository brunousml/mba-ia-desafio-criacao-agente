"""Compatibility re-exports for Wave 0 configuration module."""

from aurora.infrastructure.config import (
    VALID_PROVIDERS as PROVIDERS_VALIDOS,
)
from aurora.infrastructure.config import (
    Config,
)
from aurora.infrastructure.config import (
    load_config as carregar_config,
)

__all__ = ["PROVIDERS_VALIDOS", "Config", "carregar_config"]
