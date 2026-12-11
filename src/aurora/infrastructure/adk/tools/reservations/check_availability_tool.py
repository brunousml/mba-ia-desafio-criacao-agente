"""ADK FunctionTool builder for checking common area availability."""

from __future__ import annotations

from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora.application.use_cases.reservations import AvailabilityErrorCode, CheckAvailability
from aurora.infrastructure.adk.tools.constants import ToolName, ToolStatus
from aurora.infrastructure.adk.tools.safe_tool import safe_tool
from aurora.infrastructure.adk.tools.session_context import get_session_apartment
from aurora.infrastructure.adk.tools.tool_logging import log_tool
from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.translator import Translator


def build_check_availability_tool(
    check_availability_uc: CheckAvailability,
    translator: Translator,
) -> FunctionTool:
    """Build the `check_availability` ADK FunctionTool."""

    @safe_tool(translator=translator)
    def check_availability(
        area: str,
        date: str,
        tool_context: ToolContext,
    ) -> dict[str, Any]:
        """Check whether a common area is available on an ISO date (YYYY-MM-DD)."""
        apartment = get_session_apartment(tool_context)
        outcome = check_availability_uc.execute(area, date)
        if outcome.error_code == AvailabilityErrorCode.INVALID_AREA:
            log_tool(ToolName.CHECK_AVAILABILITY, ToolStatus.ERROR, tool_context, apartment)
            return {
                "status": ToolStatus.ERROR,
                "message": translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        if outcome.error_code == AvailabilityErrorCode.INVALID_DATE:
            log_tool(ToolName.CHECK_AVAILABILITY, ToolStatus.ERROR, tool_context, apartment)
            return {
                "status": ToolStatus.ERROR,
                "message": translator.translate(MessageKey.TOOL_COMMON_INVALID_DATE),
            }
        if outcome.area is None or outcome.date is None:
            log_tool(ToolName.CHECK_AVAILABILITY, ToolStatus.ERROR, tool_context, apartment)
            return {
                "status": ToolStatus.ERROR,
                "message": translator.translate(MessageKey.TOOL_RESERVATION_INVALID_AREA),
            }
        log_tool(ToolName.CHECK_AVAILABILITY, ToolStatus.OK, tool_context, apartment)
        return {
            "status": ToolStatus.OK,
            "area": outcome.area.id,
            "date": outcome.date,
            "available": bool(outcome.available),
        }

    return FunctionTool(check_availability)
