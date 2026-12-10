"""Translation and verification helpers for ADK tool confirmations (G1)."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from google.adk.events import Event
from google.genai import types

from aurora.domain.entities import Area, PendingConfirmation
from aurora.domain.validators import normalize_area

logger = logging.getLogger(__name__)

ADK_CONFIRMATION_TOOL_NAME = "adk_request_confirmation"

_ACTION_BY_TOOL: dict[str, str] = {
    "reserve_area": "reservar_area",
    "authorize_visitor": "autorizar_visitante",
}
_TOOL_BY_ACTION: dict[str, str] = {action: tool for tool, action in _ACTION_BY_TOOL.items()}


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

    if tool_name == "reserve_area":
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
            action=_ACTION_BY_TOOL["reserve_area"],
            details=details,
            invocation_id=invocation_id,
        )

    if tool_name == "authorize_visitor":
        raw_name = str(tool_args.get("name") or "").strip()
        raw_date = str(tool_args.get("date") or "").strip()
        return PendingConfirmation(
            id=confirmation_id,
            action=_ACTION_BY_TOOL["authorize_visitor"],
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


def extract_confirmation_state(
    events: Sequence[Event],
    areas: Sequence[Area],
    *,
    session_id: str | None = None,
) -> tuple[list[PendingConfirmation], set[str]]:
    """Compute pending confirmations (in creation order) and answered confirmation IDs."""
    requests: dict[str, PendingConfirmation] = {}
    answered: set[str] = set()

    for event in events:
        for fc in event.get_function_calls():
            if fc.name == ADK_CONFIRMATION_TOOL_NAME and fc.id:
                requests[fc.id] = translate_confirmation(
                    fc,
                    areas,
                    invocation_id=event.invocation_id,
                    session_id=session_id,
                )
        for fr in event.get_function_responses():
            if fr.name == ADK_CONFIRMATION_TOOL_NAME and fr.id:
                answered.add(fr.id)

    pending = [item for cid, item in requests.items() if cid not in answered]
    return pending, answered


def pending_confirmations(
    events: Sequence[Event],
    areas: Sequence[Area],
    *,
    session_id: str | None = None,
) -> list[PendingConfirmation]:
    """Return all currently unanswered confirmations from session events, in order."""
    pending, _answered = extract_confirmation_state(events, areas, session_id=session_id)
    return pending


def build_confirmation_response(confirmation_id: str, confirmed: bool) -> types.Content:
    """Build the ADK FunctionResponse content for an explicit confirmation decision.

    This is the ONLY place in the codebase permitted to construct a FunctionResponse for
    `adk_request_confirmation` (enforced by G1-08 and static test C-10).
    """
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=confirmation_id,
                    name="adk_request_confirmation",
                    response={"confirmed": confirmed},
                )
            )
        ],
    )


def verify_resumption(
    new_events: Sequence[Event],
    pending: PendingConfirmation,
    *,
    session_id: str | None = None,
) -> bool:
    """Check that approving a confirmation actually executed the underlying tool.

    Logs an ERROR if silent non-resumption occurs so it never goes unnoticed.
    """
    expected_tool = _TOOL_BY_ACTION.get(pending.action, pending.action)
    for event in new_events:
        for fr in event.get_function_responses():
            if fr.name == expected_tool:
                return True

    logger.error(
        "confirmation.resumption_without_execution session_id=%s confirmation_id=%s "
        "action=%s invocation_id=%s",
        session_id or "-",
        pending.id,
        pending.action,
        pending.invocation_id or "-",
    )
    return False
