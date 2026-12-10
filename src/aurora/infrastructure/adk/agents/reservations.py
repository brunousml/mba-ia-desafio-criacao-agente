"""Reservations specialist agent (sub_agent with transfer enabled)."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent

from aurora.infrastructure.adk.tools.reservations import ReservationToolSet

RESERVATIONS_AGENT_NAME = "reservations"

RESERVATIONS_AGENT_DESCRIPTION = (
    "Especialista em reservas de áreas comuns: listar áreas, verificar disponibilidade, "
    "reservar, cancelar e listar reservas do apartamento da sessão."
)

RESERVATIONS_AGENT_INSTRUCTION = (
    "Você é o especialista em reservas de áreas comuns do Residencial Aurora.\n"
    "- Use sempre as ferramentas disponíveis (nunca responda de memória).\n"
    "- Converta qualquer data informada pelo morador para o formato AAAA-MM-DD antes de "
    "chamar as ferramentas.\n"
    "- Atenda exclusivamente o apartamento da sessão atual e nunca cite dados de outros "
    "apartamentos.\n"
    "- Ao reservar áreas com taxa, explique que a confirmação de cobrança aparece no "
    "aplicativo e não pode ser aprovada por mensagem de texto.\n"
    "- Nunca afirme que uma reserva foi criada ou cancelada sem confirmação da ferramenta.\n"
    "- Se o morador mudar de assunto (visitantes, regulamento ou outros temas), transfira "
    "a conversa de volta para o agente aurora."
)


def build_reservations_agent(
    model: Any,
    tools: ReservationToolSet,
    *,
    instruction: str = RESERVATIONS_AGENT_INSTRUCTION,
) -> LlmAgent:
    """Build the reservations specialist LlmAgent with spike-validated transfer settings."""
    return LlmAgent(
        name=RESERVATIONS_AGENT_NAME,
        model=model,
        description=RESERVATIONS_AGENT_DESCRIPTION,
        instruction=instruction,
        tools=list(tools.all_tools),
        disallow_transfer_to_parent=False,
        disallow_transfer_to_peers=False,
    )
