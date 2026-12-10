"""ADK App and Runner composition for Residencial Aurora (Wave 3)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService

from aurora.application.use_cases.regulation import SearchRegulation
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.infrastructure.adk.agents import (
    build_regulation_agent,
    build_regulation_tool,
    build_reservations_agent,
    build_root_agent,
    build_visitors_agent,
)
from aurora.infrastructure.adk.session_service import create_session_service
from aurora.infrastructure.adk.tools import (
    build_regulation_tools,
    build_reservation_tools,
    build_visitor_tools,
)
from aurora.infrastructure.i18n.translator import Translator

APP_NAME = "aurora"


@dataclass(frozen=True)
class AuroraRuntime:
    """Bundled ADK App, persistent DatabaseSessionService, Runner, and root agent."""

    app: App
    session_service: DatabaseSessionService
    runner: Runner
    root_agent: LlmAgent
    _owns_session_service: bool = True

    async def close(self) -> None:
        """Close the ADK runner and, if owned, the underlying session store engine cleanly."""
        try:
            await self.runner.close()
        finally:
            if self._owns_session_service:
                await self.session_service.close()


def create_runtime(
    *,
    model: Any,
    condominium_repository: CondominiumRepository,
    regulation_search: SearchRegulation,
    sessions_db: Path | None = None,
    app_name: str = APP_NAME,
    translator: Translator | None = None,
    session_service: DatabaseSessionService | None = None,
) -> AuroraRuntime:
    """Build the definitive ADK App and Runner wired to persistent SQLite stores.

    Uses the spike-validated C4 topology: `reservations` and `visitors` as transferable
    `sub_agents`, `regulation` as an `AgentTool`, and `resumability_config=None`.
    """
    if session_service is None and sessions_db is None:
        raise ValueError("Either 'sessions_db' or 'session_service' must be provided.")
    reservation_tools = build_reservation_tools(condominium_repository, translator=translator)
    visitor_tools = build_visitor_tools(condominium_repository, translator=translator)
    regulation_tools = build_regulation_tools(regulation_search)

    reservations_agent = build_reservations_agent(model, reservation_tools)
    visitors_agent = build_visitors_agent(model, visitor_tools)
    regulation_agent = build_regulation_agent(model, regulation_tools)
    regulation_tool = build_regulation_tool(regulation_agent)

    root_agent = build_root_agent(
        model,
        reservations_agent=reservations_agent,
        visitors_agent=visitors_agent,
        regulation_tool=regulation_tool,
    )

    adk_app = App(
        name=app_name,
        root_agent=root_agent,
        resumability_config=None,
    )
    owns_session_service = session_service is None
    if session_service is not None:
        active_session_service = session_service
    elif sessions_db is not None:
        active_session_service = create_session_service(sessions_db)
    else:
        raise ValueError("Either 'sessions_db' or 'session_service' must be provided.")
    runner = Runner(app=adk_app, session_service=active_session_service)
    return AuroraRuntime(
        app=adk_app,
        session_service=active_session_service,
        runner=runner,
        root_agent=root_agent,
        _owns_session_service=owns_session_service,
    )
