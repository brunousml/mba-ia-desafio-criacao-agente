"""FastAPI routes for health checks and direct verification endpoints (Wave 1)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from aurora.application.use_cases.verification import (
    ListApartmentReservations,
    ListApartmentVisitors,
)
from aurora.interfaces.http.schemas import (
    HealthResponse,
    ReservationResponse,
    VisitorResponse,
)

router = APIRouter()


@router.get("/saude", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    """Return 200 only after lifespan initialization has completed (R7-08)."""
    if not getattr(request.app.state, "ready", False):
        raise HTTPException(status_code=503, detail="Service not ready")
    return HealthResponse(status="ok")


@router.get(
    "/apartamentos/{apartment}/reservas",
    response_model=list[ReservationResponse],
    response_model_by_alias=True,
)
def get_apartment_reservations(
    apartment: str,
    request: Request,
) -> list[ReservationResponse]:
    """Read active reservations for an apartment directly from SQLite (R7-06)."""
    use_case: ListApartmentReservations = request.app.state.list_apartment_reservations
    reservations = use_case.execute(apartment)
    return [
        ReservationResponse(code=res.code, area=res.area, date=res.date)
        for res in reservations
    ]


@router.get(
    "/apartamentos/{apartment}/visitantes",
    response_model=list[VisitorResponse],
    response_model_by_alias=True,
)
def get_apartment_visitors(
    apartment: str,
    request: Request,
) -> list[VisitorResponse]:
    """Read authorized visitors for an apartment directly from SQLite (R7-06)."""
    use_case: ListApartmentVisitors = request.app.state.list_apartment_visitors
    visitors = use_case.execute(apartment)
    return [
        VisitorResponse(name=vis.name, date=vis.date)
        for vis in visitors
    ]
