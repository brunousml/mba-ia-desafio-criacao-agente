"""ADK tools for visitor authorizations with G1 and G2 guarantees."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora.application.use_cases.visitors import AuthorizeVisitor, ListMyVisitors
from aurora.domain.exceptions.session_missing_apartment_error import SessionMissingApartmentError
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.infrastructure.adk.tools.context import (
    get_session_apartment,
    log_tool,
    safe_tool,
)
from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.translator import Translator, get_translator


@dataclass(frozen=True)
class VisitorToolSet:
    """Bundle of ADK FunctionTools for visitor authorization operations."""

    authorize_visitor: FunctionTool
    list_my_visitors: FunctionTool

    @property
    def all_tools(self) -> tuple[FunctionTool, ...]:
        return (self.authorize_visitor, self.list_my_visitors)


def build_visitor_tools(
    repository: CondominiumRepository,
    *,
    translator: Translator | None = None,
) -> VisitorToolSet:
    """Create visitor FunctionTools bound to the provided CondominiumRepository."""
    active_translator = translator or get_translator()
    authorize_visitor_uc = AuthorizeVisitor(repository)
    list_my_visitors_uc = ListMyVisitors(repository)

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

    @safe_tool(translator=active_translator)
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
                "message": active_translator.translate(
                    MessageKey.TOOL_VISITOR_CONFIRMATION_REQUIRED
                ),
            }
        if outcome.status == "invalid_name":
            log_tool("authorize_visitor", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_VISITOR_INVALID_NAME),
            }
        if outcome.status == "invalid_date":
            log_tool("authorize_visitor", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_COMMON_INVALID_DATE),
            }
        if outcome.visitor is None:
            log_tool("authorize_visitor", "error", tool_context, apartment)
            return {
                "status": "error",
                "message": active_translator.translate(MessageKey.TOOL_VISITOR_INVALID_NAME),
            }
        log_tool("authorize_visitor", "authorized", tool_context, apartment)
        return {
            "status": "authorized",
            "name": outcome.visitor.name,
            "date": outcome.visitor.date,
        }

    @safe_tool(translator=active_translator)
    def list_my_visitors(tool_context: ToolContext) -> dict[str, Any]:
        """List authorized visitors belonging to the current session apartment."""
        apartment = get_session_apartment(tool_context)
        visitors = list_my_visitors_uc.execute(apartment)
        log_tool("list_my_visitors", "ok", tool_context, apartment)
        return {
            "status": "ok",
            "visitors": [{"name": item.name, "date": item.date} for item in visitors],
        }

    return VisitorToolSet(
        authorize_visitor=FunctionTool(
            authorize_visitor,
            require_confirmation=_needs_visitor_confirmation,
        ),
        list_my_visitors=FunctionTool(list_my_visitors),
    )
