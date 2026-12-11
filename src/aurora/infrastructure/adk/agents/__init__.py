"""ADK agent builders and lazy root_agent export for `adk web`."""

from __future__ import annotations

from typing import Any

from aurora.infrastructure.adk.agents.default_root_agent import (
    build_default_root_agent,
    get_default_root_agent,
)
from aurora.infrastructure.adk.agents.regulation import (
    REGULATION_AGENT_DESCRIPTION,
    REGULATION_AGENT_INSTRUCTION,
    REGULATION_AGENT_NAME,
    build_regulation_agent,
    build_regulation_tool,
)
from aurora.infrastructure.adk.agents.reservations import (
    RESERVATIONS_AGENT_DESCRIPTION,
    RESERVATIONS_AGENT_INSTRUCTION,
    RESERVATIONS_AGENT_NAME,
    build_reservations_agent,
)
from aurora.infrastructure.adk.agents.root import (
    ROOT_AGENT_DESCRIPTION,
    ROOT_AGENT_INSTRUCTION,
    ROOT_AGENT_NAME,
    build_root_agent,
)
from aurora.infrastructure.adk.agents.visitors import (
    VISITORS_AGENT_DESCRIPTION,
    VISITORS_AGENT_INSTRUCTION,
    VISITORS_AGENT_NAME,
    build_visitors_agent,
)

__all__ = [
    "REGULATION_AGENT_DESCRIPTION",
    "REGULATION_AGENT_INSTRUCTION",
    "REGULATION_AGENT_NAME",
    "RESERVATIONS_AGENT_DESCRIPTION",
    "RESERVATIONS_AGENT_INSTRUCTION",
    "RESERVATIONS_AGENT_NAME",
    "ROOT_AGENT_DESCRIPTION",
    "ROOT_AGENT_INSTRUCTION",
    "ROOT_AGENT_NAME",
    "VISITORS_AGENT_DESCRIPTION",
    "VISITORS_AGENT_INSTRUCTION",
    "VISITORS_AGENT_NAME",
    "build_default_root_agent",
    "build_regulation_agent",
    "build_regulation_tool",
    "build_reservations_agent",
    "build_root_agent",
    "build_visitors_agent",
    "get_default_root_agent",
]


def __getattr__(name: str) -> Any:
    if name == "root_agent":
        return get_default_root_agent()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
