"""Constants for ADK tool names and structured execution statuses."""

from __future__ import annotations

from enum import StrEnum


class ToolName(StrEnum):
    """Canonical names of ADK FunctionTools exposed to agents."""

    LIST_AREAS = "list_areas"
    CHECK_AVAILABILITY = "check_availability"
    RESERVE_AREA = "reserve_area"
    CANCEL_RESERVATION = "cancel_reservation"
    LIST_MY_RESERVATIONS = "list_my_reservations"
    AUTHORIZE_VISITOR = "authorize_visitor"
    LIST_MY_VISITORS = "list_my_visitors"
    SEARCH_REGULATION = "search_regulation"


class ToolStatus(StrEnum):
    """Structured status values emitted in ADK tool payloads and execution logs."""

    OK = "ok"
    ERROR = "error"
    TEMPORARY_ERROR = "temporary_error"
    CREATED = "created"
    UNAVAILABLE = "unavailable"
    CANCELLED = "cancelled"
    NOT_FOUND = "not_found"
    AUTHORIZED = "authorized"
