"""Default root_agent builder and lazy singleton cache for `adk web`."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from aurora.infrastructure.adk.agents.regulation import (
    build_regulation_agent,
    build_regulation_tool,
)
from aurora.infrastructure.adk.agents.reservations import build_reservations_agent
from aurora.infrastructure.adk.agents.root import build_root_agent
from aurora.infrastructure.adk.agents.visitors import build_visitors_agent

_cached_root_agent: LlmAgent | None = None


def build_default_root_agent() -> LlmAgent:
    """Build the default root_agent wired from environment config (used by `adk web`)."""
    from aurora.application.use_cases.regulation import SearchRegulation
    from aurora.application.use_cases.restore_data import InitializeCondominiumData
    from aurora.infrastructure.adk.tools import (
        build_regulation_tools,
        build_reservation_tools,
        build_visitor_tools,
    )
    from aurora.infrastructure.config import load_config
    from aurora.infrastructure.data_dir import resolve_data_dir
    from aurora.infrastructure.i18n.translator import get_translator
    from aurora.infrastructure.llm.factory import create_model
    from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
    from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource
    from aurora.infrastructure.regulation.bm25_search import Bm25RegulationRepository
    from aurora.infrastructure.regulation.markdown_parser import load_regulation_index

    cfg = load_config()
    data_dir = resolve_data_dir()
    repository = SqlAlchemyCondominiumRepository(cfg.condominium_db)
    InitializeCondominiumData(repository, JsonSeedDataSource(data_dir)).execute()

    regulation_index = load_regulation_index(data_dir / "regulamento.md")
    regulation_search = SearchRegulation(Bm25RegulationRepository(regulation_index))
    translator = get_translator(cfg.aurora_locale)

    model = create_model(cfg)
    reservations_agent = build_reservations_agent(
        model, build_reservation_tools(repository, translator=translator)
    )
    visitors_agent = build_visitors_agent(
        model, build_visitor_tools(repository, translator=translator)
    )
    regulation_agent = build_regulation_agent(model, build_regulation_tools(regulation_search))
    regulation_tool = build_regulation_tool(regulation_agent)
    return build_root_agent(
        model,
        reservations_agent=reservations_agent,
        visitors_agent=visitors_agent,
        regulation_tool=regulation_tool,
    )


def get_default_root_agent() -> LlmAgent:
    """Return the lazily initialized default root_agent singleton."""
    global _cached_root_agent
    if _cached_root_agent is None:
        _cached_root_agent = build_default_root_agent()
    return _cached_root_agent
