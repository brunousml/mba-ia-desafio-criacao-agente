"""Health-check HTTP route."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from aurora.interfaces.http.schemas import HealthResponse

router = APIRouter()


@router.get("/saude", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    """Return 200 only after lifespan initialization has completed (R7-08)."""
    if not getattr(request.app.state, "ready", False):
        raise HTTPException(status_code=503, detail="Service not ready")
    return HealthResponse(status="ok")
