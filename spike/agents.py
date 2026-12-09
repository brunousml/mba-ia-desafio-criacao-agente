"""Minimal agents and test table for the confirmation spike."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import AgentTool, FunctionTool, ToolContext


def init_test_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path, timeout=5.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS test_reservations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                area TEXT NOT NULL,
                date TEXT NOT NULL,
                apartment TEXT NOT NULL,
                thread_name TEXT NOT NULL
            )
            """
        )
        conn.commit()


def list_test_reservations(db_path: Path) -> list[dict[str, Any]]:
    with sqlite3.connect(db_path, timeout=5.0) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, area, date, apartment, thread_name FROM test_reservations ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]


def build_agents(
    *,
    model: Any,
    db_path: Path,
    disallow_transfer: bool = True,
    confirmation_mode: str = "require_confirmation",
) -> tuple[LlmAgent, FunctionTool]:
    """Create the root, specialist and lookup (AgentTool) agents.

    Args:
        model: LLM model (Gemini string, LiteLlm or FakeModel).
        db_path: Path of the test SQLite database.
        disallow_transfer: If True, set disallow_transfer_to_parent/peers on the specialist.
        confirmation_mode: 'require_confirmation' or 'request_confirmation'.
    """
    init_test_db(db_path)

    def read_rule(topic: str) -> dict[str, Any]:
        """Look up an internal regulation rule by topic."""
        return {
            "topic": topic,
            "rule": "Silencio obrigatorio entre 22h e 08h. INTERNAL_SECRET_CHAPTER_1.",
        }

    if confirmation_mode == "require_confirmation":

        def record(area: str, date: str, tool_context: ToolContext) -> dict[str, Any]:
            """Record a test reservation for the session apartment."""
            apartment = str(tool_context.state.get("apartment", "UNKNOWN"))
            t_name = threading.current_thread().name
            with sqlite3.connect(db_path, timeout=5.0) as conn:
                conn.execute("PRAGMA busy_timeout=5000")
                cur = conn.execute(
                    "INSERT INTO test_reservations (area, date, apartment, thread_name) VALUES (?, ?, ?, ?)",
                    (area, date, apartment, t_name),
                )
                conn.commit()
                row_id = cur.lastrowid
            return {
                "status": "recorded",
                "id": row_id,
                "area": area,
                "date": date,
                "apartment": apartment,
                "thread_name": t_name,
            }

        record_tool = FunctionTool(record, require_confirmation=True)
    else:

        def record(area: str, date: str, tool_context: ToolContext) -> dict[str, Any]:
            """Record a test reservation using manual request_confirmation."""
            conf = tool_context.tool_confirmation
            if not conf:
                tool_context.request_confirmation(
                    hint=f"Confirmar reserva de {area} em {date}?",
                    payload={"area": area, "date": date},
                )
                return {"status": "pending_confirmation"}
            if not conf.confirmed:
                return {"status": "denied"}
            apartment = str(tool_context.state.get("apartment", "UNKNOWN"))
            t_name = threading.current_thread().name
            with sqlite3.connect(db_path, timeout=5.0) as conn:
                conn.execute("PRAGMA busy_timeout=5000")
                cur = conn.execute(
                    "INSERT INTO test_reservations (area, date, apartment, thread_name) VALUES (?, ?, ?, ?)",
                    (area, date, apartment, t_name),
                )
                conn.commit()
                row_id = cur.lastrowid
            return {
                "status": "recorded",
                "id": row_id,
                "area": area,
                "date": date,
                "apartment": apartment,
                "thread_name": t_name,
            }

        record_tool = FunctionTool(record)

    lookup = LlmAgent(
        name="lookup",
        model=model,
        description="Consulta regras do regulamento do condominio.",
        instruction="Use a tool read_rule para responder sobre regras do condominio.",
        tools=[read_rule],
    )

    specialist = LlmAgent(
        name="specialist",
        model=model,
        description="Especialista responsavel por gravar reservas de areas comuns.",
        instruction=(
            "Voce e o especialista em reservas. Quando o morador pedir para reservar ou gravar "
            "uma area, chame a tool record(area, date). Se o assunto nao for reserva e voce puder "
            "transferir, transfira para o agente root."
        ),
        tools=[record_tool],
        disallow_transfer_to_parent=disallow_transfer,
        disallow_transfer_to_peers=disallow_transfer,
    )

    root_agent = LlmAgent(
        name="root",
        model=model,
        description="Atendente principal do Residencial Aurora.",
        instruction=(
            "Voce e o atendente principal do Residencial Aurora. "
            "Para reservar ou gravar uma area, transfira para o agente specialist. "
            "Para duvidas de regulamento ou silencio, use a tool lookup. "
            "Para assuntos gerais ou saudacoes, responda diretamente."
        ),
        sub_agents=[specialist],
        tools=[AgentTool(agent=lookup)],
    )

    return root_agent, record_tool
