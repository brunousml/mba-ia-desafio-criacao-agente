"""Visitors specialist agent (sub_agent with transfer enabled)."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent

from aurora.infrastructure.adk.tools.visitors import VisitorToolSet

VISITORS_AGENT_NAME = "visitors"

VISITORS_AGENT_DESCRIPTION = (
    "Especialista em visitantes: autorizar entrada de visitantes e listar visitantes "
    "autorizados do apartamento da sessão."
)

VISITORS_AGENT_INSTRUCTION = (
    "Você é o especialista em autorização de visitantes do Residencial Aurora.\n"
    "- Use sempre as ferramentas disponíveis (nunca responda de memória).\n"
    "- Converta qualquer data informada pelo morador para o formato AAAA-MM-DD antes de "
    "chamar as ferramentas.\n"
    "- Atenda exclusivamente o apartamento da sessão atual e nunca cite dados de outros "
    "apartamentos.\n"
    "- Explique que a confirmação de autorização de acesso aparece no aplicativo e não "
    "pode ser aprovada por mensagem de texto.\n"
    "- Nunca afirme que um visitante foi autorizado sem confirmação da ferramenta.\n"
    "- Se o morador mudar de assunto (reservas, regulamento ou outros temas), transfira "
    "a conversa de volta para o agente aurora."
)


def build_visitors_agent(
    model: Any,
    tools: VisitorToolSet,
    *,
    instruction: str = VISITORS_AGENT_INSTRUCTION,
) -> LlmAgent:
    """Build the visitors specialist LlmAgent with spike-validated transfer settings."""
    return LlmAgent(
        name=VISITORS_AGENT_NAME,
        model=model,
        description=VISITORS_AGENT_DESCRIPTION,
        instruction=instruction,
        tools=list(tools.all_tools),
        disallow_transfer_to_parent=False,
        disallow_transfer_to_peers=False,
    )
