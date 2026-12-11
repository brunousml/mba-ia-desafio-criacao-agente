"""Verification HTTP response schemas for reservations and visitors."""

from __future__ import annotations

from pydantic import Field

from aurora.interfaces.http.schemas.base import AuroraOutputSchema


class ReservationResponse(AuroraOutputSchema):
    code: str = Field(serialization_alias="codigo", validation_alias="codigo")
    area: str = Field(serialization_alias="area", validation_alias="area")
    date: str = Field(serialization_alias="data", validation_alias="data")


class VisitorResponse(AuroraOutputSchema):
    name: str = Field(serialization_alias="nome", validation_alias="nome")
    date: str = Field(serialization_alias="data", validation_alias="data")
