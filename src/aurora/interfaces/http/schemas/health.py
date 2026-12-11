"""Health-check HTTP response schema."""

from __future__ import annotations

from pydantic import Field

from aurora.interfaces.http.schemas.base import AuroraOutputSchema


class HealthResponse(AuroraOutputSchema):
    status: str = Field(default="ok", serialization_alias="status")
