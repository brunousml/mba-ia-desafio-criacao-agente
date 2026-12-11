"""Structured execution logging for ADK tools."""

from __future__ import annotations

import logging

from aurora.infrastructure.adk.tools.session_context import session_id_of

logger = logging.getLogger(__name__)


def log_tool(tool: str, status: str, tool_context: object, apartment: str) -> None:
    """Emit the `tool.executed` line (never free-text arguments or listing results)."""
    logger.info(
        "tool.executed tool=%s status=%s session_id=%s apartment=%s",
        tool,
        status,
        session_id_of(tool_context),
        apartment,
    )
