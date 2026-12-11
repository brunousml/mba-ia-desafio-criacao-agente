"""Extraction of pending and answered confirmation states from ADK session events."""

from __future__ import annotations

from collections.abc import Sequence

from google.adk.events import Event

from aurora.domain.entities import Area, PendingConfirmation
from aurora.infrastructure.adk.confirmations.constants import ADK_CONFIRMATION_TOOL_NAME
from aurora.infrastructure.adk.confirmations.translator import translate_confirmation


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
