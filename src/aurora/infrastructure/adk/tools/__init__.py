"""ADK tool factories enforcing Guarantees G1, G2, G4, and G5."""

from aurora.infrastructure.adk.tools.context import (
    APARTMENT_STATE_KEY,
    get_session_apartment,
    safe_tool,
)
from aurora.infrastructure.adk.tools.messages import (
    CONFIRMATION_REQUIRED_MSG,
    DATE_UNAVAILABLE_MSG,
    INVALID_AREA_MSG,
    INVALID_DATE_MSG,
    INVALID_SESSION_MSG,
    INVALID_VISITOR_NAME_MSG,
    RESERVATION_NOT_FOUND_MSG,
    TEMPORARY_ERROR_MSG,
    VISITOR_CONFIRMATION_REQUIRED_MSG,
)
from aurora.infrastructure.adk.tools.regulation import RegulationToolSet, build_regulation_tools
from aurora.infrastructure.adk.tools.reservations import (
    ReservationToolSet,
    build_reservation_tools,
)
from aurora.infrastructure.adk.tools.visitors import VisitorToolSet, build_visitor_tools

__all__ = [
    "APARTMENT_STATE_KEY",
    "CONFIRMATION_REQUIRED_MSG",
    "DATE_UNAVAILABLE_MSG",
    "INVALID_AREA_MSG",
    "INVALID_DATE_MSG",
    "INVALID_SESSION_MSG",
    "INVALID_VISITOR_NAME_MSG",
    "RESERVATION_NOT_FOUND_MSG",
    "TEMPORARY_ERROR_MSG",
    "VISITOR_CONFIRMATION_REQUIRED_MSG",
    "RegulationToolSet",
    "ReservationToolSet",
    "VisitorToolSet",
    "build_regulation_tools",
    "build_reservation_tools",
    "build_visitor_tools",
    "get_session_apartment",
    "safe_tool",
]
