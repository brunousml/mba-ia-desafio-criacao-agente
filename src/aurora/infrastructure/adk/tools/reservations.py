"""ADK tools for common area reservations with G1, G2, and G5 guarantees."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora.application.use_cases.reservations import (
    CancelReservation,
    CheckAvailability,
    ListAreas,
    ListMyReservations,
    ReserveArea,
)
from aurora.domain.exceptions.session_missing_apartment_error import SessionMissingApartmentError
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.infrastructure.adk.tools.context import (
    get_session_apartment,
    log_tool,
    safe_tool,
)
from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.translator import Translator, get_translator


@dataclass(frozen=True)
class ReservationToolSet:
    """Bundle of ADK FunctionTools for common area reservation operations."""

    list_areas: FunctionTool
    check_availability: FunctionTool
    reserve_area: FunctionTool
    cancel_reservation: FunctionTool
    list_my_reservations: FunctionTool

    @property
    def all_tools(self) -> tuple[FunctionTool, ...]:
        return (
            self.list_areas,
            self.check_availability,
            self.reserve_area,
            self.cancel_reservation,
            self.list_my_reservations,
        )


def build_reservation_tools(
    repository: CondominiumRepository,
    *,
    translator: Translator | None = None,
) -> ReservationToolSet:
    """Create reservation FunctionTools bound to the provided CondominiumRepository."""
    active_translator = translator or get_translator()
    list_areas_uc = ListAreas(repository)
    check_availability_uc = CheckAvailability(repository)
    reserve_area_uc = ReserveArea(repository)
    cancel_reservation_uc = CancelReservation(repository)
    list_my_reservations_uc = ListMyReservations(repository)

    def list_areas() -> dict[str, Any]:
        """List all bookable common areas in the condominium with their ids, names, and fees."""
        areas = list_areas_uc.execute()
        return {
            "status": "ok",
            "areas": [{"id": area.id, "name": area.name, "fee": area.fee} for area in areas],
        }

    @safe_tool(translator=active_translator)
    def check_availability(
        area: str,
        date: str,
        tool_context: ToolContext,
    ) -> dict[str, Any]:
        """Check whether a common area is available on an ISO date (YYYY-MM-DD)."""
        apartment = get_session_apartment(tool_context)
        outcome = check_availability_uc.execute(area, date)
        if outcome.error_code == "invalid_area":
            log_tool("check_availability", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        if outcome.error_code == "invalid_date":
            log_tool("check_availability", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_COMMON_INVALID_DATE),
            }
        if outcome.area is None or outcome.date is None:
            log_tool("check_availability", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        log_tool("check_availability", "ok", tool_context, apartment)
        return {
            "status": "ok",
            "area": outcome.area.id,
            "date": outcome.date,
            "available": bool(outcome.available),
        }

    def _needs_reservation_confirmation(
        area: str,
        date: str,
        tool_context: ToolContext,
    ) -> bool:
        try:
            get_session_apartment(tool_context)
        except SessionMissingApartmentError:
            return False
        if tool_context.tool_confirmation is not None:
            return True
        return reserve_area_uc.requires_confirmation(area, date)

    @safe_tool(translator=active_translator)
    def reserve_area(
        area: str,
        date: str,
        tool_context: ToolContext,
    ) -> dict[str, Any]:
        """Reserve a common area on an ISO date (YYYY-MM-DD) for the current session apartment."""
        apartment = get_session_apartment(tool_context)
        confirmation = tool_context.tool_confirmation
        outcome = reserve_area_uc.execute(
            apartment,
            area,
            date,
            confirmed=confirmation is not None and bool(confirmation.confirmed),
        )
        if outcome.status == "confirmation_required":
            log_tool("reserve_area", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(
                    MessageKey.TOOL_RESERVATION_CONFIRMATION_REQUIRED
                ),
            }
        if outcome.status == "invalid_area":
            log_tool("reserve_area", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        if outcome.status == "invalid_date":
            log_tool("reserve_area", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_COMMON_INVALID_DATE),
            }
        if outcome.status == "unavailable":
            if outcome.area is None or outcome.date is None:
                log_tool("reserve_area", "error", tool_context, apartment)
                return {
                    "status": "error",
                    "message": active_translator.translate(
                        MessageKey.TOOL_RESERVATION_INVALID_AREA
                    ),
                }
            log_tool("reserve_area", "unavailable", tool_context, apartment)
            return {
                "status": "unavailable",
                "area": outcome.area.id,
                "date": outcome.date,
                "message": active_translator.translate(
                    MessageKey.TOOL_RESERVATION_DATE_UNAVAILABLE
                ),
            }
        if outcome.reservation is None:
            log_tool("reserve_area", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        log_tool("reserve_area", "created", tool_context, apartment)
        return {
            "status": "created",
            "code": outcome.reservation.code,
            "area": outcome.reservation.area,
            "date": outcome.reservation.date,
        }

    @safe_tool(translator=active_translator)
    def cancel_reservation(
        area: str,
        date: str,
        tool_context: ToolContext,
    ) -> dict[str, Any]:
        """Cancel an active reservation for the current session apartment by area and date."""
        apartment = get_session_apartment(tool_context)
        outcome = cancel_reservation_uc.execute(apartment, area, date)
        if outcome.status == "invalid_area":
            log_tool("cancel_reservation", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        if outcome.status == "invalid_date":
            log_tool("cancel_reservation", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_COMMON_INVALID_DATE),
            }
        if outcome.area is None or outcome.date is None:
            log_tool("cancel_reservation", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        if outcome.status == "not_found":
            log_tool("cancel_reservation", "not_found", tool_context, apartment)
            return {
                "status": "not_found",
                "area": outcome.area.id,
                "date": outcome.date,
                "message": active_translator.translate(MessageKey.TOOL_RESERVATION_NOT_FOUND),
            }
        log_tool("cancel_reservation", "cancelled", tool_context, apartment)
        return {
            "status": "cancelled",
            "area": outcome.area.id,
            "date": outcome.date,
        }

    @safe_tool(translator=active_translator)
    def list_my_reservations(tool_context: ToolContext) -> dict[str, Any]:
        """List active common area reservations belonging to the current session apartment."""
        apartment = get_session_apartment(tool_context)
        reservations = list_my_reservations_uc.execute(apartment)
        log_tool("list_my_reservations", "ok", tool_context, apartment)
        return {
            "status": "ok",
            "reservations": [
                {"code": item.code, "area": item.area, "date": item.date} for item in reservations
            ],
        }

    return ReservationToolSet(
        list_areas=FunctionTool(list_areas),
        check_availability=FunctionTool(check_availability),
        reserve_area=FunctionTool(
            reserve_area,
            require_confirmation=_needs_reservation_confirmation,
        ),
        cancel_reservation=FunctionTool(cancel_reservation),
        list_my_reservations=FunctionTool(list_my_reservations),
    )
