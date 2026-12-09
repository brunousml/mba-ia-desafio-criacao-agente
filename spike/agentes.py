"""Agentes mínimos e tabela de teste para o spike da confirmação."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import AgentTool, FunctionTool, ToolContext


def inicializar_banco_teste(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path, timeout=5.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reservas_teste (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                area TEXT NOT NULL,
                data TEXT NOT NULL,
                apartamento TEXT NOT NULL,
                thread_name TEXT NOT NULL
            )
            """
        )
        conn.commit()


def listar_reservas_teste(db_path: Path) -> list[dict[str, Any]]:
    with sqlite3.connect(db_path, timeout=5.0) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, area, data, apartamento, thread_name FROM reservas_teste ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]


def criar_agentes(
    *,
    model: Any,
    db_path: Path,
    disallow_transfer: bool = True,
    modo_confirmacao: str = "require_confirmation",
) -> tuple[LlmAgent, FunctionTool]:
    """Cria principal, especialista e consulta (AgentTool).

    Args:
        model: Modelo LLM (string Gemini, LiteLlm ou ModeloFalso).
        db_path: Caminho do banco SQLite de teste.
        disallow_transfer: Se True, aplica disallow_transfer_to_parent/peers no especialista.
        modo_confirmacao: 'require_confirmation' ou 'request_confirmation'.
    """
    inicializar_banco_teste(db_path)

    def ler_regra(tema: str) -> dict[str, Any]:
        """Consulta uma regra interna do regulamento pelo tema."""
        return {
            "tema": tema,
            "regra": "Silencio obrigatorio entre 22h e 08h. SEGREDO_INTERNO_CAPITULO_1.",
        }

    if modo_confirmacao == "require_confirmation":
        def gravar(area: str, data: str, tool_context: ToolContext) -> dict[str, Any]:
            """Grava uma reserva de teste para o apartamento da sessao."""
            apto = str(tool_context.state.get("apartamento", "DESCONHECIDO"))
            t_name = threading.current_thread().name
            with sqlite3.connect(db_path, timeout=5.0) as conn:
                conn.execute("PRAGMA busy_timeout=5000")
                cur = conn.execute(
                    "INSERT INTO reservas_teste (area, data, apartamento, thread_name) VALUES (?, ?, ?, ?)",
                    (area, data, apto, t_name),
                )
                conn.commit()
                row_id = cur.lastrowid
            return {
                "status": "gravado",
                "id": row_id,
                "area": area,
                "data": data,
                "apartamento": apto,
                "thread_name": t_name,
            }

        gravar_tool = FunctionTool(gravar, require_confirmation=True)
    else:
        def gravar(area: str, data: str, tool_context: ToolContext) -> dict[str, Any]:
            """Grava uma reserva de teste usando request_confirmation manual."""
            conf = tool_context.tool_confirmation
            if not conf:
                tool_context.request_confirmation(
                    hint=f"Confirmar reserva de {area} em {data}?",
                    payload={"area": area, "data": data},
                )
                return {"status": "pendente_confirmacao"}
            if not conf.confirmed:
                return {"status": "negada"}
            apto = str(tool_context.state.get("apartamento", "DESCONHECIDO"))
            t_name = threading.current_thread().name
            with sqlite3.connect(db_path, timeout=5.0) as conn:
                conn.execute("PRAGMA busy_timeout=5000")
                cur = conn.execute(
                    "INSERT INTO reservas_teste (area, data, apartamento, thread_name) VALUES (?, ?, ?, ?)",
                    (area, data, apto, t_name),
                )
                conn.commit()
                row_id = cur.lastrowid
            return {
                "status": "gravado",
                "id": row_id,
                "area": area,
                "data": data,
                "apartamento": apto,
                "thread_name": t_name,
            }

        gravar_tool = FunctionTool(gravar)

    consulta = LlmAgent(
        name="consulta",
        model=model,
        description="Consulta regras do regulamento do condominio.",
        instruction="Use a tool ler_regra para responder sobre regras do condominio.",
        tools=[ler_regra],
    )

    especialista = LlmAgent(
        name="especialista",
        model=model,
        description="Especialista responsavel por gravar reservas de areas comuns.",
        instruction=(
            "Voce e o especialista em reservas. Quando o morador pedir para reservar ou gravar "
            "uma area, chame a tool gravar(area, data). Se o assunto nao for reserva e voce puder "
            "transferir, transfira para o principal."
        ),
        tools=[gravar_tool],
        disallow_transfer_to_parent=disallow_transfer,
        disallow_transfer_to_peers=disallow_transfer,
    )

    principal = LlmAgent(
        name="principal",
        model=model,
        description="Atendente principal do Residencial Aurora.",
        instruction=(
            "Voce e o atendente principal do Residencial Aurora. "
            "Para reservar ou gravar uma area, transfira para o agente especialista. "
            "Para duvidas de regulamento ou silencio, use a tool consulta. "
            "Para assuntos gerais ou saudacoes, responda diretamente."
        ),
        sub_agents=[especialista],
        tools=[AgentTool(agent=consulta)],
    )

    return principal, gravar_tool
