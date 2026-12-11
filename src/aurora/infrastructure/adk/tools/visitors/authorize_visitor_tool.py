"""ADK FunctionTool builder for authorizing condominium visitors (G1, G2)."""

from __future__ import annotations

from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora.application.use_cases.visitors import AuthorizeVisitor
from aurora.domain.exceptions.session_missing_apartment_error import SessionMissingApartmentError
from aurora.infrastructure.adk.tools.safe_tool import safe_tool
from aurora.infrastructure.adk.tools.session_context import get_session_apartment
from aurora.infrastructure.adk.tools.tool_logging import log_tool
from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.translator import Translator


def build_authorize_visitor_tool(
    authorize_visitor_uc: AuthorizeVisitor,
    translator: Translator,
) -> FunctionTool:
    """Build the `authorize_visitor` ADK FunctionTool with dynamic G1 confirmation predicate."""

    def _needs_visitor_confirmation(
        name: str,
        date: str,
        tool_context: ToolContext,
    ) -> bool:
        try:
            get_session_apartment(tool_context)
        except SessionMissingApartmentError:
            return False
        if tool_context.tool_confirmation is not None:
            return True
        return authorize_visitor_uc.requires_confirmation(name, date)

    @safe_tool(translator=translator)
    def authorize_visitor(
        name: str,
        date: str,
        tool_context: ToolContext,
    ) -> dict[str, Any]:
        """Authorize a visitor entry on an ISO date (YYYY-MM-DD) for the session apartment."""
        apartment = get_session_apartment(tool_context)
        confirmation = tool_context.tool_confirmation
        outcome = authorize_visitor_uc.execute(
            apartment,
            name,
            date,
            confirmed=confirmation is not None and bool(confirmation.confirmed),
        )
        if outcome.status == "confirmation_required":
            log_tool("authorize_visitor", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": translator.translate(MessageKey.TOOL_VISITOR_CONFIRMATION_REQUIRED),
            }
        if outcome.status == "invalid_name":
            log_tool("authorize_visitor", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": translator.translate(MessageKey.TOOL_VISITOR_INVALID_NAME),
            }
        if outcome.status == "invalid_date":
            log_tool("authorize_visitor", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": translator.translate(MessageKey.TOOL_COMMON_INVALID_DATE),
            }
        if outcome.visitor is None:
            log_tool("authorize_visitor", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": translator.translate(MessageKey.TOOL_VISITOR_INVALID_NAME),
            }
        log_tool("authorize_visitor", "authorized", tool_context, apartment)
        return {
            "status": "authorized",
            "name": outcome.visitor.name,
            "date": outcome.visitor.date,
        }

    return FunctionTool(
        authorize_visitor,
        require_confirmation=_needs_visitor_confirmation,
    )
