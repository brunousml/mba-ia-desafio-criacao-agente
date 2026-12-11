"""Shared resolution of the read-only `dados/` directory."""

from __future__ import annotations

import os
from pathlib import Path


def resolve_data_dir(explicit: Path | None = None) -> Path:
    """Resolve the read-only `dados/` directory path."""
    if explicit is not None:
        return explicit

    env_dir = os.environ.get("AURORA_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir)

    cwd_candidate = Path.cwd() / "dados"
    if cwd_candidate.is_dir():
        return cwd_candidate

    # Fallback relative to repository/package root (src/aurora/infrastructure/ -> dados)
    repo_candidate = Path(__file__).resolve().parents[3] / "dados"
    if repo_candidate.is_dir():
        return repo_candidate

    return cwd_candidate
