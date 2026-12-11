"""ADK FunctionTool builder for listing bookable common areas."""

from __future__ import annotations

from typing import Any

from google.adk.tools import FunctionTool

from aurora.application.use_cases.reservations import ListAreas
from aurora.infrastructure.adk.tools.constants import ToolStatus


def build_list_areas_tool(list_areas_uc: ListAreas) -> FunctionTool:
    """Build the `list_areas` ADK FunctionTool."""

    def list_areas() -> dict[str, Any]:
        """List all bookable common areas in the condominium with their ids, names, and fees."""
        areas = list_areas_uc.execute()
        return {
            "status": ToolStatus.OK,
            "areas": [{"id": area.id, "name": area.name, "fee": area.fee} for area in areas],
        }

    return FunctionTool(list_areas)
