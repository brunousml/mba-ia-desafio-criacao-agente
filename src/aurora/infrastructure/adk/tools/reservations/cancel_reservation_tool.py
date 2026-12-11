"""ADK FunctionTool builder for cancelling common area reservations."""

from __future__ import annotations

from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora.application.use_cases.reservations import CancelReservation
from aurora.infrastructure.adk.tools.safe_tool import safe_tool
from aurora.infrastructure.adk.tools.session_context import get_session_apartment
from aurora.infrastructure.adk.tools.tool_logging import log_tool
from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.translator import Translator


def build_cancel_reservation_tool(
    cancel_reservation_uc: CancelReservation,
    translator: Translator,
) -> FunctionTool:
    """Build the `cancel_reservation` ADK FunctionTool."""

    @safe_tool(translator=translator)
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
                "message": translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        if outcome.status == "invalid_date":
            log_tool("cancel_reservation", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": translator.translate(MessageKey.TOOL_COMMON_INVALID_DATE),
            }
        if outcome.area is None or outcome.date is None:
            log_tool("cancel_reservation", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        if outcome.status == "not_found":
            log_tool("cancel_reservation", "not_found", tool_context, apartment)
            return {
                "status": "not_found",
                "area": outcome.area.id,
                "date": outcome.date,
                "message": translator.translate(MessageKey.TOOL_RESERVATION_NOT_FOUND),
            }
        log_tool("cancel_reservation", "cancelled", tool_context, apartment)
        return {
            "status": "cancelled",
            "area": outcome.area.id,
            "date": outcome.date,
        }

    return FunctionTool(cancel_reservation)
