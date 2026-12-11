"""Combined FastAPI router aggregating health, verification, and conversation routes."""

from __future__ import annotations

from fastapi import APIRouter

from aurora.interfaces.http.routes.conversations import router as conversations_router
from aurora.interfaces.http.routes.health import router as health_router
from aurora.interfaces.http.routes.verification import router as verification_router

router = APIRouter()
router.include_router(health_router)
router.include_router(verification_router)
router.include_router(conversations_router)

__all__ = ["router"]
