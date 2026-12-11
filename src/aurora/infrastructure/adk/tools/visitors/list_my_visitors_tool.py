"""ADK FunctionTool builder for listing authorized visitors of the current session apartment."""

from __future__ import annotations

from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora.application.use_cases.visitors import ListMyVisitors
from aurora.infrastructure.adk.tools.constants import ToolName, ToolStatus
from aurora.infrastructure.adk.tools.safe_tool import safe_tool
from aurora.infrastructure.adk.tools.session_context import get_session_apartment
from aurora.infrastructure.adk.tools.tool_logging import log_tool
from aurora.infrastructure.i18n.translator import Translator


def build_list_my_visitors_tool(
    list_my_visitors_uc: ListMyVisitors,
    translator: Translator,
) -> FunctionTool:
    """Build the `list_my_visitors` ADK FunctionTool."""

    @safe_tool(translator=translator)
    def list_my_visitors(tool_context: ToolContext) -> dict[str, Any]:
        """List authorized visitors belonging to the current session apartment."""
        apartment = get_session_apartment(tool_context)
        visitors = list_my_visitors_uc.execute(apartment)
        log_tool(ToolName.LIST_MY_VISITORS, ToolStatus.OK, tool_context, apartment)
        return {
            "status": ToolStatus.OK,
            "visitors": [{"name": item.name, "date": item.date} for item in visitors],
        }

    return FunctionTool(list_my_visitors)
