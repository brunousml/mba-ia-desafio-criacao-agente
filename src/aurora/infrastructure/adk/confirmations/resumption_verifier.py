"""Verification that approved ADK confirmations resume and execute their underlying tool."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from google.adk.events import Event

from aurora.domain.entities import PendingConfirmation
from aurora.infrastructure.adk.confirmations.constants import TOOL_BY_ACTION

logger = logging.getLogger(__name__)


def verify_resumption(
    new_events: Sequence[Event],
    pending: PendingConfirmation,
    *,
    session_id: str | None = None,
) -> bool:
    """Check that approving a confirmation actually executed the underlying tool.

    Logs an ERROR if silent non-resumption occurs so it never goes unnoticed.
    """
    expected_tool = TOOL_BY_ACTION.get(pending.action, pending.action)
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
