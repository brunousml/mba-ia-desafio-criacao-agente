"""Conversation HTTP request and response schemas."""

from __future__ import annotations

from typing import Any

from pydantic import Field, StrictBool, StrictStr

from aurora.interfaces.http.schemas.base import AuroraInputSchema, AuroraOutputSchema


class CreateSessionRequest(AuroraInputSchema):
    apartment: StrictStr = Field(alias="apartamento", min_length=1)


class CreateSessionResponse(AuroraOutputSchema):
    session_id: str = Field(serialization_alias="session_id")


class SendMessageRequest(AuroraInputSchema):
    text: StrictStr = Field(alias="texto", min_length=1)


class ConfirmActionRequest(AuroraInputSchema):
    id: StrictStr = Field(alias="id", min_length=1)
    confirmed: StrictBool = Field(alias="confirmado")


class PendingConfirmationResponse(AuroraOutputSchema):
    id: str = Field(serialization_alias="id")
    action: str = Field(serialization_alias="acao")
    details: dict[str, Any] = Field(default_factory=dict, serialization_alias="detalhes")


class ConversationResponse(AuroraOutputSchema):
    reply: str = Field(serialization_alias="resposta")
    pending_confirmations: list[PendingConfirmationResponse] = Field(
        default_factory=list,
        serialization_alias="confirmacoes_pendentes",
    )
