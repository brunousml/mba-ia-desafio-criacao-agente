"""Verification HTTP routes for reading persisted reservations and visitors."""

from __future__ import annotations

from fastapi import APIRouter, Request

from aurora.application.use_cases.verification import (
    ListApartmentReservations,
    ListApartmentVisitors,
)
from aurora.interfaces.http.schemas import ReservationResponse, VisitorResponse

router = APIRouter()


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
        ReservationResponse(code=res.code, area=res.area, date=res.date) for res in reservations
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
    return [VisitorResponse(name=vis.name, date=vis.date) for vis in visitors]
