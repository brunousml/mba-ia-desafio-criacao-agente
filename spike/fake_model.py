"""Scripted fake model (BaseLlm) for deterministic spike runs."""

from __future__ import annotations

import re
from typing import Any, AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import PrivateAttr


def _tool_names(llm_request: LlmRequest) -> set[str]:
    names: set[str] = set()
    if llm_request.config and llm_request.config.tools:
        for tool in llm_request.config.tools:
            if tool.function_declarations:
                for decl in tool.function_declarations:
                    if decl.name:
                        names.add(decl.name)
    return names


def _last_user_text(llm_request: LlmRequest) -> str:
    for content in reversed(llm_request.contents):
        if content.role == "user" and content.parts:
            if content.parts[0].text and content.parts[0].text.startswith("For context:"):
                continue
            for part in reversed(content.parts):
                if part.text:
                    return part.text
    return ""


def _last_function_response(llm_request: LlmRequest) -> types.FunctionResponse | None:
    if not llm_request.contents:
        return None
    last = llm_request.contents[-1]
    if not last.parts:
        return None
    for part in reversed(last.parts):
        if part.function_response:
            return part.function_response
    return None


class FakeModel(BaseLlm):
    """Deterministic BaseLlm routing actions by agent and available tools."""

    model: str = "fake-model"
    _call_count: int = PrivateAttr(default=0)
    _fail_next_call: bool = PrivateAttr(default=False)
    _decl_history: list[dict[str, Any]] = PrivateAttr(default_factory=list)

    def arm_failure(self) -> None:
        self._fail_next_call = True

    def reset_failure(self) -> None:
        self._fail_next_call = False

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"fake-model.*"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self._call_count += 1

        if self._fail_next_call:
            self._fail_next_call = False
            raise RuntimeError("Simulated model failure (S-11)")

        tools = _tool_names(llm_request)
        last_fr = _last_function_response(llm_request)
        text = _last_user_text(llm_request)
        text_low = text.lower()

        # 1. Lookup agent (has the read_rule tool)
        if "read_rule" in tools:
            if last_fr and last_fr.name == "read_rule":
                resp = last_fr.response or {}
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[types.Part(text=f"Rule: {resp.get('rule', '')}")],
                    )
                )
                return
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="read_rule", args={"topic": "silencio"}
                            )
                        )
                    ],
                )
            )
            return

        # 2. Specialist agent (has the record tool)
        if "record" in tools:
            if last_fr and last_fr.name == "record":
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part(text=f"Specialist finished recording: {last_fr.response}")
                        ],
                    )
                )
                return

            if "principal" in text_low or "assunto geral" in text_low:
                if "transfer_to_agent" in tools:
                    yield LlmResponse(
                        content=types.Content(
                            role="model",
                            parts=[
                                types.Part(
                                    function_call=types.FunctionCall(
                                        name="transfer_to_agent",
                                        args={"agent_name": "root"},
                                    )
                                )
                            ],
                        )
                    )
                    return
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[types.Part(text="Specialist answered (without returning to root)")],
                    )
                )
                return

            if "reservar" in text_low or "record" in text_low:
                m_area = re.search(r"area=(\S+)", text_low)
                m_date = re.search(r"date=(\S+)", text_low)
                area = m_area.group(1) if m_area else "salao"
                date = m_date.group(1) if m_date else "2026-12-20"
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part(
                                function_call=types.FunctionCall(
                                    name="record",
                                    args={"area": area, "date": date},
                                )
                            )
                        ],
                    )
                )
                return

            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part(text=f"Specialist answered: {text}")],
                )
            )
            return

        # 3. Root agent (has the lookup AgentTool and transfer_to_agent)
        if last_fr and last_fr.name == "lookup":
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part(text=f"Root (via lookup): {last_fr.response}")],
                )
            )
            return

        if ("reservar" in text_low or "record" in text_low) and "transfer_to_agent" in tools:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="transfer_to_agent",
                                args={"agent_name": "specialist"},
                            )
                        )
                    ],
                )
            )
            return

        if ("regulamento" in text_low or "silencio" in text_low) and "lookup" in tools:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="lookup",
                                args={"request": text},
                            )
                        )
                    ],
                )
            )
            return

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=f"Root answered: {text}")],
            )
        )
