"""Constants for ADK tool confirmations (G1)."""

from __future__ import annotations

ADK_CONFIRMATION_TOOL_NAME = "adk_request_confirmation"

ACTION_BY_TOOL: dict[str, str] = {
    "reserve_area": "reservar_area",
    "authorize_visitor": "autorizar_visitante",
}

TOOL_BY_ACTION: dict[str, str] = {action: tool for tool, action in ACTION_BY_TOOL.items()}
