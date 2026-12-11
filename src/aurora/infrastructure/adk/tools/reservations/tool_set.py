"""ReservationToolSet bundle and factory for common area reservation ADK tools."""

from __future__ import annotations

from dataclasses import dataclass

from google.adk.tools import FunctionTool

from aurora.application.use_cases.reservations import (
    CancelReservation,
    CheckAvailability,
    ListAreas,
    ListMyReservations,
    ReserveArea,
)
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.infrastructure.adk.tools.reservations.cancel_reservation_tool import (
    build_cancel_reservation_tool,
)
from aurora.infrastructure.adk.tools.reservations.check_availability_tool import (
    build_check_availability_tool,
)
from aurora.infrastructure.adk.tools.reservations.list_areas_tool import build_list_areas_tool
from aurora.infrastructure.adk.tools.reservations.list_my_reservations_tool import (
    build_list_my_reservations_tool,
)
from aurora.infrastructure.adk.tools.reservations.reserve_area_tool import build_reserve_area_tool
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
    return ReservationToolSet(
        list_areas=build_list_areas_tool(ListAreas(repository)),
        check_availability=build_check_availability_tool(
            CheckAvailability(repository), active_translator
        ),
        reserve_area=build_reserve_area_tool(ReserveArea(repository), active_translator),
        cancel_reservation=build_cancel_reservation_tool(
            CancelReservation(repository), active_translator
        ),
        list_my_reservations=build_list_my_reservations_tool(
            ListMyReservations(repository), active_translator
        ),
    )
