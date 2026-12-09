"""Modelo falso roteirizado (BaseLlm) para testes determinísticos do spike."""

from __future__ import annotations

import re
from typing import Any, AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import PrivateAttr


def _nomes_tools(llm_request: LlmRequest) -> set[str]:
    nomes: set[str] = set()
    if llm_request.config and llm_request.config.tools:
        for tool in llm_request.config.tools:
            if tool.function_declarations:
                for decl in tool.function_declarations:
                    if decl.name:
                        nomes.add(decl.name)
    return nomes


def _ultimo_texto_usuario(llm_request: LlmRequest) -> str:
    for content in reversed(llm_request.contents):
        if content.role == "user" and content.parts:
            if content.parts[0].text and content.parts[0].text.startswith("For context:"):
                continue
            for part in reversed(content.parts):
                if part.text:
                    return part.text
    return ""


def _ultima_function_response(llm_request: LlmRequest) -> types.FunctionResponse | None:
    if not llm_request.contents:
        return None
    ultimo = llm_request.contents[-1]
    if not ultimo.parts:
        return None
    for part in reversed(ultimo.parts):
        if part.function_response:
            return part.function_response
    return None


class ModeloFalso(BaseLlm):
    """BaseLlm determinístico que roteia ações conforme o agente e as tools disponíveis."""

    model: str = "modelo-falso"
    _contador_chamadas: int = PrivateAttr(default=0)
    _falhar_proxima_chamada: bool = PrivateAttr(default=False)
    _historico_decls: list[dict[str, Any]] = PrivateAttr(default_factory=list)

    def armar_falha(self) -> None:
        self._falhar_proxima_chamada = True

    def resetar_falha(self) -> None:
        self._falhar_proxima_chamada = False

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"modelo-falso.*"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self._contador_chamadas += 1

        if self._falhar_proxima_chamada:
            self._falhar_proxima_chamada = False
            raise RuntimeError("Falha simulada do modelo (S-11)")

        tools = _nomes_tools(llm_request)
        ultima_fr = _ultima_function_response(llm_request)
        texto = _ultimo_texto_usuario(llm_request)
        texto_low = texto.lower()

        # 1. Agente consulta (tem a tool ler_regra)
        if "ler_regra" in tools:
            if ultima_fr and ultima_fr.name == "ler_regra":
                resp = ultima_fr.response or {}
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[types.Part(text=f"Regulamento: {resp.get('regra', '')}")],
                    )
                )
                return
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="ler_regra", args={"tema": "silencio"}
                            )
                        )
                    ],
                )
            )
            return

        # 2. Agente especialista (tem a tool gravar)
        if "gravar" in tools:
            if ultima_fr and ultima_fr.name == "gravar":
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part(
                                text=f"Especialista concluiu gravar: {ultima_fr.response}"
                            )
                        ],
                    )
                )
                return

            if "principal" in texto_low or "assunto geral" in texto_low:
                if "transfer_to_agent" in tools:
                    yield LlmResponse(
                        content=types.Content(
                            role="model",
                            parts=[
                                types.Part(
                                    function_call=types.FunctionCall(
                                        name="transfer_to_agent",
                                        args={"agent_name": "principal"},
                                    )
                                )
                            ],
                        )
                    )
                    return
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[types.Part(text="Especialista respondeu (sem voltar ao principal)")],
                    )
                )
                return

            if "reservar" in texto_low or "gravar" in texto_low:
                m_area = re.search(r"area=(\S+)", texto_low)
                m_data = re.search(r"data=(\S+)", texto_low)
                area = m_area.group(1) if m_area else "salao"
                data = m_data.group(1) if m_data else "2026-12-20"
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part(
                                function_call=types.FunctionCall(
                                    name="gravar",
                                    args={"area": area, "data": data},
                                )
                            )
                        ],
                    )
                )
                return

            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part(text=f"Especialista respondeu: {texto}")],
                )
            )
            return

        # 3. Agente principal (tem AgentTool consulta e transfer_to_agent)
        if ultima_fr and ultima_fr.name == "consulta":
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            text=f"Principal (via consulta): {ultima_fr.response}"
                        )
                    ],
                )
            )
            return

        if ("reservar" in texto_low or "gravar" in texto_low) and "transfer_to_agent" in tools:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="transfer_to_agent",
                                args={"agent_name": "especialista"},
                            )
                        )
                    ],
                )
            )
            return

        if ("regulamento" in texto_low or "silencio" in texto_low) and "consulta" in tools:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="consulta",
                                args={"request": texto},
                            )
                        )
                    ],
                )
            )
            return

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=f"Principal respondeu: {texto}")],
            )
        )
