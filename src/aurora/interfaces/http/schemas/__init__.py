"""Pydantic v2 HTTP DTOs with English fields and PT-BR JSON aliases for the evaluator contract."""

from __future__ import annotations

from aurora.interfaces.http.schemas.base import AuroraInputSchema, AuroraOutputSchema
from aurora.interfaces.http.schemas.conversations import (
    ConfirmActionRequest,
    ConversationResponse,
    CreateSessionRequest,
    CreateSessionResponse,
    PendingConfirmationResponse,
    SendMessageRequest,
)
from aurora.interfaces.http.schemas.health import HealthResponse
from aurora.interfaces.http.schemas.verification import ReservationResponse, VisitorResponse

__all__ = [
    "AuroraInputSchema",
    "AuroraOutputSchema",
    "ConfirmActionRequest",
    "ConversationResponse",
    "CreateSessionRequest",
    "CreateSessionResponse",
    "HealthResponse",
    "PendingConfirmationResponse",
    "ReservationResponse",
    "SendMessageRequest",
    "VisitorResponse",
]
