"""Root coordinator agent for Residencial Aurora (R1, G4)."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools.agent_tool import AgentTool

ROOT_AGENT_NAME = "aurora"

ROOT_AGENT_DESCRIPTION = (
    "Assistente virtual principal do Residencial Aurora que atende moradores e encaminha "
    "demandas aos especialistas."
)

ROOT_AGENT_INSTRUCTION = (
    "Você é o assistente virtual do Residencial Aurora.\n"
    "- Encaminhe pedidos de reservas, disponibilidade, cancelamento ou listagem de áreas "
    "comuns para o especialista reservations.\n"
    "- Encaminhe pedidos de autorização ou listagem de visitantes para o especialista "
    "visitors.\n"
    "- Para dúvidas sobre regras do condomínio, consulte a ferramenta regulation e repasse "
    "a resposta ao morador.\n"
    "- Nunca afirme que realizou uma reserva, cancelamento ou autorização que não tenha sido "
    "executada por um especialista.\n"
    "- Nunca invente regras do condomínio nem dados de apartamentos.\n"
    "- Para assuntos fora do escopo do condomínio, responda com educação informando que "
    "ajuda apenas com questões do Residencial Aurora."
)


def build_root_agent(
    model: Any,
    *,
    reservations_agent: LlmAgent,
    visitors_agent: LlmAgent,
    regulation_tool: AgentTool,
    instruction: str = ROOT_AGENT_INSTRUCTION,
) -> LlmAgent:
    """Build the root coordinator LlmAgent without data tools or regulation text."""
    return LlmAgent(
        name=ROOT_AGENT_NAME,
        model=model,
        description=ROOT_AGENT_DESCRIPTION,
        instruction=instruction,
        tools=[regulation_tool],
        sub_agents=[reservations_agent, visitors_agent],
    )
