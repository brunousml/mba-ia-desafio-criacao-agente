"""Package-level CLI entrypoints referenced by pyproject.toml scripts."""

from aurora.interfaces.cli import api
from aurora.interfaces.cli import restore as restaurar

__all__ = ["api", "restaurar"]
