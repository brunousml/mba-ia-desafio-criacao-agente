"""ADK FunctionTool builder for creating common area reservations (G1, G2, G5)."""

from __future__ import annotations

from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora.application.use_cases.reservations import ReserveArea, ReserveAreaStatus
from aurora.domain.exceptions.session_missing_apartment_error import SessionMissingApartmentError
from aurora.infrastructure.adk.tools.constants import ToolName, ToolStatus
from aurora.infrastructure.adk.tools.safe_tool import safe_tool
from aurora.infrastructure.adk.tools.session_context import get_session_apartment
from aurora.infrastructure.adk.tools.tool_logging import log_tool
from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.translator import Translator


def build_reserve_area_tool(
    reserve_area_uc: ReserveArea,
    translator: Translator,
) -> FunctionTool:
    """Build the `reserve_area` ADK FunctionTool with dynamic G1 confirmation predicate."""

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

    @safe_tool(translator=translator)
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
        if outcome.status == ReserveAreaStatus.CONFIRMATION_REQUIRED:
            log_tool(ToolName.RESERVE_AREA, ToolStatus.ERROR, tool_context, apartment)
            return {
                "status": ToolStatus.ERROR,
                "message": translator.translate(MessageKey.TOOL_RESERVATION_CONFIRMATION_REQUIRED),
            }
        if outcome.status == ReserveAreaStatus.INVALID_AREA:
            log_tool(ToolName.RESERVE_AREA, ToolStatus.ERROR, tool_context, apartment)
            return {
                "status": ToolStatus.ERROR,
                "message": translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        if outcome.status == ReserveAreaStatus.INVALID_DATE:
            log_tool(ToolName.RESERVE_AREA, ToolStatus.ERROR, tool_context, apartment)
            return {
                "status": ToolStatus.ERROR,
                "message": translator.translate(MessageKey.TOOL_COMMON_INVALID_DATE),
            }
        if outcome.status == ReserveAreaStatus.UNAVAILABLE:
            if outcome.area is None or outcome.date is None:
                log_tool(ToolName.RESERVE_AREA, ToolStatus.ERROR, tool_context, apartment)
                return {
                    "status": ToolStatus.ERROR,
                    "message": translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
                }
            log_tool(ToolName.RESERVE_AREA, ToolStatus.UNAVAILABLE, tool_context, apartment)
            return {
                "status": ToolStatus.UNAVAILABLE,
                "area": outcome.area.id,
                "date": outcome.date,
                "message": translator.translate(MessageKey.TOOL_RESERVATION_DATE_UNAVAILABLE),
            }
        if outcome.reservation is None:
            log_tool(ToolName.RESERVE_AREA, ToolStatus.ERROR, tool_context, apartment)
            return {
                "status": ToolStatus.ERROR,
                "message": translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        log_tool(ToolName.RESERVE_AREA, ToolStatus.CREATED, tool_context, apartment)
        return {
            "status": ToolStatus.CREATED,
            "code": outcome.reservation.code,
            "area": outcome.reservation.area,
            "date": outcome.reservation.date,
        }

    return FunctionTool(
        reserve_area,
        require_confirmation=_needs_reservation_confirmation,
    )
