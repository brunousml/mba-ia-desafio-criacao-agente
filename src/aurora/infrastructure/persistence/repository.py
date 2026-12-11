"""Backward-compatible re-export for SqlAlchemyCondominiumRepository."""

from aurora.infrastructure.persistence.repositories.condominium_repository import (
    SqlAlchemyCondominiumRepository,
)

__all__ = ["SqlAlchemyCondominiumRepository"]
