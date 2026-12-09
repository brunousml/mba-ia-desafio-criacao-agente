"""Pydantic v2 HTTP DTOs with English fields and PT-BR JSON aliases for the evaluator contract."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr


class _AuroraInputSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=False)


class _AuroraOutputSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class HealthResponse(_AuroraOutputSchema):
    status: str = Field(default="ok", serialization_alias="status")


class ReservationResponse(_AuroraOutputSchema):
    code: str = Field(serialization_alias="codigo", validation_alias="codigo")
    area: str = Field(serialization_alias="area", validation_alias="area")
    date: str = Field(serialization_alias="data", validation_alias="data")


class VisitorResponse(_AuroraOutputSchema):
    name: str = Field(serialization_alias="nome", validation_alias="nome")
    date: str = Field(serialization_alias="data", validation_alias="data")


class CreateSessionRequest(_AuroraInputSchema):
    apartment: StrictStr = Field(alias="apartamento", min_length=1)


class CreateSessionResponse(_AuroraOutputSchema):
    session_id: str = Field(serialization_alias="session_id")


class SendMessageRequest(_AuroraInputSchema):
    text: StrictStr = Field(alias="texto", min_length=1)


class ConfirmActionRequest(_AuroraInputSchema):
    id: StrictStr = Field(alias="id", min_length=1)
    confirmed: StrictBool = Field(alias="confirmado")


class PendingConfirmationResponse(_AuroraOutputSchema):
    id: str = Field(serialization_alias="id")
    action: str = Field(serialization_alias="acao")
    details: dict[str, Any] = Field(default_factory=dict, serialization_alias="detalhes")


class ConversationResponse(_AuroraOutputSchema):
    reply: str = Field(serialization_alias="resposta")
    pending_confirmations: list[PendingConfirmationResponse] = Field(
        default_factory=list,
        serialization_alias="confirmacoes_pendentes",
    )
