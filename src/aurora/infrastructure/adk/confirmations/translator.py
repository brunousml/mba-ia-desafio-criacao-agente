"""Translation of ADK confirmation function calls into domain PendingConfirmation objects."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from google.genai import types

from aurora.domain.entities import Area, PendingConfirmation
from aurora.domain.validators import normalize_area
from aurora.infrastructure.adk.confirmations.constants import ACTION_BY_TOOL
from aurora.infrastructure.adk.tools.constants import ToolName

logger = logging.getLogger(__name__)


def translate_confirmation(
    function_call: types.FunctionCall,
    areas: Sequence[Area],
    *,
    invocation_id: str | None = None,
    session_id: str | None = None,
) -> PendingConfirmation:
    """Translate an ADK `adk_request_confirmation` function call into a PendingConfirmation."""
    confirmation_id = function_call.id or ""
    args = function_call.args if isinstance(function_call.args, dict) else {}
    raw_original = args.get("originalFunctionCall") or args.get("original_function_call")
    original = raw_original if isinstance(raw_original, dict) else {}

    tool_name = str(original.get("name") or "")
    raw_tool_args = original.get("args")
    tool_args = raw_tool_args if isinstance(raw_tool_args, dict) else {}

    if tool_name == ToolName.RESERVE_AREA:
        raw_area = str(tool_args.get("area") or "").strip()
        raw_date = str(tool_args.get("date") or "").strip()
        resolved_area = normalize_area(raw_area, areas)
        details: dict[str, str | float] = {
            "area": resolved_area.id if resolved_area is not None else raw_area,
            "data": raw_date,
        }
        if resolved_area is not None:
            details["taxa"] = float(resolved_area.fee)
        return PendingConfirmation(
            id=confirmation_id,
            action=ACTION_BY_TOOL[ToolName.RESERVE_AREA],
            details=details,
            invocation_id=invocation_id,
        )

    if tool_name == ToolName.AUTHORIZE_VISITOR:
        raw_name = str(tool_args.get("name") or "").strip()
        raw_date = str(tool_args.get("date") or "").strip()
        return PendingConfirmation(
            id=confirmation_id,
            action=ACTION_BY_TOOL[ToolName.AUTHORIZE_VISITOR],
            details={"nome": raw_name, "data": raw_date},
            invocation_id=invocation_id,
        )

    logger.error(
        "confirmation.unknown_action session_id=%s tool_name=%s",
        session_id or "-",
        tool_name or "-",
    )
    return PendingConfirmation(
        id=confirmation_id,
        action=tool_name or "unknown",
        details={},
        invocation_id=invocation_id,
    )
