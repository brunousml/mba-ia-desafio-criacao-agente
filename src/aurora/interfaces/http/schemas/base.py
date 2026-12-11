"""Base Pydantic v2 schemas for HTTP input and output DTOs."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class AuroraInputSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=False)


class AuroraOutputSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
