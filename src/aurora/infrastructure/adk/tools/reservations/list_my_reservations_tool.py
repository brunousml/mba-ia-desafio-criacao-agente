"""ADK FunctionTool builder for listing active reservations of the current session apartment."""

from __future__ import annotations

from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora.application.use_cases.reservations import ListMyReservations
from aurora.infrastructure.adk.tools.constants import ToolName, ToolStatus
from aurora.infrastructure.adk.tools.safe_tool import safe_tool
from aurora.infrastructure.adk.tools.session_context import get_session_apartment
from aurora.infrastructure.adk.tools.tool_logging import log_tool
from aurora.infrastructure.i18n.translator import Translator


def build_list_my_reservations_tool(
    list_my_reservations_uc: ListMyReservations,
    translator: Translator,
) -> FunctionTool:
    """Build the `list_my_reservations` ADK FunctionTool."""

    @safe_tool(translator=translator)
    def list_my_reservations(tool_context: ToolContext) -> dict[str, Any]:
        """List active common area reservations belonging to the current session apartment."""
        apartment = get_session_apartment(tool_context)
        reservations = list_my_reservations_uc.execute(apartment)
        log_tool(ToolName.LIST_MY_RESERVATIONS, ToolStatus.OK, tool_context, apartment)
        return {
            "status": ToolStatus.OK,
            "reservations": [
                {"code": item.code, "area": item.area, "date": item.date} for item in reservations
            ],
        }

    return FunctionTool(list_my_reservations)
