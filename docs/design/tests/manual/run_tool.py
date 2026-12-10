"""Manual validation helper: call a Wave 2 ADK tool from the terminal.

Goes through the real `FunctionTool.run_async`, so the confirmation gate (G1) is
exercised. Only the ToolContext is a stand-in, because there is no Runner yet.

Usage:
    uv run python docs/design/tests/manual/run_tool.py APT TOOL [key=value ...]
        [--approve | --deny]
    uv run python docs/design/tests/manual/run_tool.py dispute AREA DATE

APT is the apartment placed in the session state; use `-` for an empty state.
The database is CONDOMINIUM_DB (default var/condominium.db).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from aurora.application.use_cases.regulation import SearchRegulation
from aurora.infrastructure.adk.tools import (
    build_regulation_tools,
    build_reservation_tools,
    build_visitor_tools,
)
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import resolve_data_dir
from aurora.infrastructure.regulation.bm25_search import Bm25RegulationRepository
from aurora.infrastructure.regulation.markdown_parser import load_regulation_index


class ManualToolContext:
    def __init__(self, apartment: str, approved: bool | None) -> None:
        self.state = {} if apartment == "-" else {"apartment": apartment}
        self.actions = SimpleNamespace(skip_summarization=False)
        self.tool_confirmation = None if approved is None else SimpleNamespace(confirmed=approved)
        self.confirmation_requested = False

    def request_confirmation(self, hint: str = "", payload: Any = None) -> None:
        self.confirmation_requested = True


def dispute(repository: SqlAlchemyCondominiumRepository, area: str, date: str) -> None:
    """Ten threads from different apartments write the same area and date at once (G5)."""
    apartments = ["101", "102", "201", "202", "301"] * 2
    barrier = threading.Barrier(len(apartments))
    results: list[str] = []

    def worker(apartment: str) -> None:
        barrier.wait()
        outcome = repository.create_reservation(apartment, area, date)
        results.append(type(outcome).__name__)

    threads = [threading.Thread(target=worker, args=(apt,)) for apt in apartments]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    print({name: results.count(name) for name in sorted(set(results))})


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        sys.exit(__doc__)
    db_path = Path(os.environ.get("CONDOMINIUM_DB", "").strip() or "var/condominium.db")
    if not db_path.is_file():
        sys.exit(f"Banco {db_path} não existe. Rode `uv run aurora-restaurar` antes.")
    repository = SqlAlchemyCondominiumRepository(db_path)

    if argv[0] == "dispute":
        dispute(repository, argv[1], argv[2])
        return

    index = load_regulation_index(resolve_data_dir(None) / "regulamento.md")
    tool_sets = (
        build_reservation_tools(repository),
        build_visitor_tools(repository),
        build_regulation_tools(SearchRegulation(Bm25RegulationRepository(index))),
    )
    tools = {tool.name: tool for tool_set in tool_sets for tool in tool_set.all_tools}

    apartment, name, *rest = argv
    approved = True if "--approve" in rest else False if "--deny" in rest else None
    args = dict(item.split("=", 1) for item in rest if not item.startswith("--"))
    context = ManualToolContext(apartment, approved)
    context_arg: Any = context

    result = asyncio.run(tools[name].run_async(args=args, tool_context=context_arg))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"confirmacao_pedida: {context.confirmation_requested}")


if __name__ == "__main__":
    main(sys.argv[1:])
