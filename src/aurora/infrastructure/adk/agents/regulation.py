"""Regulation specialist agent exposed to the root agent via AgentTool (G4)."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools.agent_tool import AgentTool

from aurora.infrastructure.adk.tools.regulation import RegulationToolSet

REGULATION_AGENT_NAME = "regulation"

REGULATION_AGENT_DESCRIPTION = (
    "Especialista no regulamento interno do Residencial Aurora: consulta artigos e regras "
    "do condomínio."
)

REGULATION_AGENT_INSTRUCTION = (
    "Você é o especialista no regulamento interno do Residencial Aurora.\n"
    "- Sempre chame a ferramenta search_regulation com a dúvida do morador antes de responder.\n"
    "- Responda exclusivamente com base nos artigos devolvidos pela ferramenta, citando o "
    "número de cada artigo utilizado (por exemplo, Art. 22).\n"
    "- Se a ferramenta indicar que nada foi encontrado ou que os artigos não cobrem a dúvida, "
    "informe claramente que não encontrou regra sobre o assunto no regulamento.\n"
    "- Nunca invente regras, horários, valores ou números de artigos."
)


def build_regulation_agent(
    model: Any,
    tools: RegulationToolSet,
    *,
    instruction: str = REGULATION_AGENT_INSTRUCTION,
) -> LlmAgent:
    """Build the regulation specialist LlmAgent backed by deterministic search."""
    return LlmAgent(
        name=REGULATION_AGENT_NAME,
        model=model,
        description=REGULATION_AGENT_DESCRIPTION,
        instruction=instruction,
        tools=list(tools.all_tools),
    )


def build_regulation_tool(agent: LlmAgent) -> AgentTool:
    """Wrap the regulation specialist as an AgentTool so only the final answer enters events."""
    return AgentTool(agent=agent)
