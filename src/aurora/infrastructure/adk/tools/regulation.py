"""ADK tool for deterministic condominium regulation lookup (G4)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from google.adk.tools import FunctionTool

from aurora.application.use_cases.regulation import SearchRegulation


@dataclass(frozen=True)
class RegulationToolSet:
    """Bundle of ADK FunctionTools for regulation lookup."""

    search_regulation: FunctionTool

    @property
    def all_tools(self) -> tuple[FunctionTool, ...]:
        return (self.search_regulation,)


def build_regulation_tools(search_use_case: SearchRegulation) -> RegulationToolSet:
    """Create the regulation lookup FunctionTool returning at most 2 articles of 1 chapter."""

    def search_regulation(query: str) -> dict[str, Any]:
        """Search the condominium internal regulation for articles answering the question."""
        result = search_use_case.execute(query)
        if result is None:
            return {"encontrado": False}
        return {
            "encontrado": True,
            "capitulo": f"{result.chapter_number} — {result.chapter_title}",
            "artigos": [
                {"numero": article.number, "texto": article.text} for article in result.articles
            ],
        }

    return RegulationToolSet(
        search_regulation=FunctionTool(search_regulation),
    )
