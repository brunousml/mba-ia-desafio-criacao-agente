"""Constants for ADK tool confirmations (G1)."""

from __future__ import annotations

from enum import StrEnum

from aurora.infrastructure.adk.tools.constants import ToolName

ADK_CONFIRMATION_TOOL_NAME = "adk_request_confirmation"


class ConfirmationAction(StrEnum):
    """External PT-BR action names exposed in pending confirmation payloads."""

    RESERVE_AREA = "reservar_area"
    AUTHORIZE_VISITOR = "autorizar_visitante"


ACTION_BY_TOOL: dict[str, str] = {
    ToolName.RESERVE_AREA: ConfirmationAction.RESERVE_AREA,
    ToolName.AUTHORIZE_VISITOR: ConfirmationAction.AUTHORIZE_VISITOR,
}

TOOL_BY_ACTION: dict[str, str] = {action: tool for tool, action in ACTION_BY_TOOL.items()}
