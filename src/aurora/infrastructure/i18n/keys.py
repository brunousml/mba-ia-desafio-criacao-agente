"""Stable semantic keys for resident-facing internationalized messages."""

from __future__ import annotations

from enum import StrEnum


class MessageKey(StrEnum):
    """Message keys resolved through locale catalogs."""

    TOOL_SESSION_INVALID = "tool.session.invalid"
    TOOL_TEMPORARY_ERROR = "tool.temporary_error"
    TOOL_COMMON_INVALID_DATE = "tool.common.invalid_date"
    TOOL_RESERVATION_NOT_FOUND = "tool.reservation.not_found"
    TOOL_RESERVATION_DATE_UNAVAILABLE = "tool.reservation.date_unavailable"
    TOOL_RESERVATION_CONFIRMATION_REQUIRED = "tool.reservation.confirmation_required"
    TOOL_RESERVATION_INVALID_AREA = "tool.reservation.invalid_area"
    TOOL_VISITOR_INVALID_NAME = "tool.visitor.invalid_name"
    TOOL_VISITOR_CONFIRMATION_REQUIRED = "tool.visitor.confirmation_required"
