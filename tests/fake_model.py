"""Scripted BaseLlm double for deterministic ADK runs without a real model."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field


def call(tool_name: str, /, **args: str) -> types.Part:
    """Build a scripted function call turn."""
    return types.Part(function_call=types.FunctionCall(name=tool_name, args=args))


class ScriptedLlm(BaseLlm):
    """Return the scripted parts in order, then a fixed text once the script is over.

    All agents of an app share one instance, so the script follows the execution order.
    """

    model: str = "scripted-llm"
    script: list[types.Part] = Field(default_factory=list)

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"scripted-llm"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        part = self.script.pop(0) if self.script else types.Part(text="ok")
        yield LlmResponse(content=types.Content(role="model", parts=[part]))
