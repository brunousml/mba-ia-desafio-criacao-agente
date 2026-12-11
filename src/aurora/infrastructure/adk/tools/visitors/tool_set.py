"""VisitorToolSet bundle and factory for visitor authorization ADK tools."""

from __future__ import annotations

from dataclasses import dataclass

from google.adk.tools import FunctionTool

from aurora.application.use_cases.visitors import AuthorizeVisitor, ListMyVisitors
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.infrastructure.adk.tools.visitors.authorize_visitor_tool import (
    build_authorize_visitor_tool,
)
from aurora.infrastructure.adk.tools.visitors.list_my_visitors_tool import (
    build_list_my_visitors_tool,
)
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
    return VisitorToolSet(
        authorize_visitor=build_authorize_visitor_tool(
            AuthorizeVisitor(repository), active_translator
        ),
        list_my_visitors=build_list_my_visitors_tool(ListMyVisitors(repository), active_translator),
    )
