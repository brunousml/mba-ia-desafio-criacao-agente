"""Run the reservation and visitor confirmation flows through a real ADK Runner.

Used by the integration test and to (re)record tests/fixtures/events:

    uv run python tests/confirmation_flow.py
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fake_model import ScriptedLlm, call
from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.runners import Runner
from google.genai import types

from aurora.application.use_cases.restore_data import RestoreCondominiumData
from aurora.infrastructure.adk.session_service import create_session_service
from aurora.infrastructure.adk.tools import build_reservation_tools, build_visitor_tools
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "events"
CONFIRMATION_CALL = "adk_request_confirmation"


@dataclass(frozen=True)
class Action:
    """One confirmable action: the specialist, the tool call and the resident's request."""

    agent: str
    tool: str
    args: dict[str, str]
    request: str


RESERVATION = Action(
    agent="reservas",
    tool="reserve_area",
    args={"area": "salao-de-festas", "date": "2030-04-20"},
    request="Reserve o salão de festas para 2030-04-20.",
)
VISITOR = Action(
    agent="visitantes",
    tool="authorize_visitor",
    args={"name": "Joana Ribeiro", "date": "2030-04-26"},
    request="Autorize a entrada de Joana Ribeiro em 2030-04-26.",
)


async def run_confirmation_flow(
    work_dir: Path, *, confirmed: bool, action: Action = RESERVATION
) -> tuple[list[dict[str, Any]], int]:
    """Request a confirmable action, answer it, and return (events, rows created for 101)."""
    repo = SqlAlchemyCondominiumRepository(work_dir / "condominium.db")
    try:
        RestoreCondominiumData(repo, JsonSeedDataSource()).execute()

        def rows() -> int:
            if action.tool == VISITOR.tool:
                return len(repo.list_visitors("101"))
            return len(repo.list_active_reservations("101"))

        before = rows()
        tool = (
            build_visitor_tools(repo).authorize_visitor
            if action.tool == VISITOR.tool
            else build_reservation_tools(repo).reserve_area
        )
        model = ScriptedLlm(
            script=[
                call("transfer_to_agent", agent_name=action.agent),
                call(action.tool, **action.args),
            ]
        )
        specialist = LlmAgent(
            name=action.agent,
            model=model,
            tools=[tool],
        )
        root = LlmAgent(name="aurora", model=model, sub_agents=[specialist])
        service = create_session_service(work_dir / "sessions.db")
        runner = Runner(app=App(name="aurora", root_agent=root), session_service=service)
        session = await service.create_session(
            app_name="aurora", user_id="resident", state={"apartment": "101"}
        )

        async def send(part: types.Part) -> None:
            message = types.Content(role="user", parts=[part])
            async for _ in runner.run_async(
                user_id="resident", session_id=session.id, new_message=message
            ):
                pass

        async def events() -> list[Any]:
            stored = await service.get_session(
                app_name="aurora", user_id="resident", session_id=session.id
            )
            assert stored is not None
            return stored.events

        await send(types.Part(text=action.request))
        pending = [
            fc
            for event in await events()
            for fc in event.get_function_calls()
            if fc.name == CONFIRMATION_CALL
        ]
        assert len(pending) == 1
        assert rows() == before

        await send(
            types.Part(
                function_response=types.FunctionResponse(
                    id=pending[0].id,
                    name=CONFIRMATION_CALL,
                    response={"confirmed": confirmed},
                )
            )
        )
        dumped = [
            event.model_dump(mode="json", by_alias=True, exclude_none=True)
            for event in await events()
        ]
        return dumped, rows() - before
    finally:
        repo.dispose()


def _record() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    for name, confirmed in (("s1_approved", True), ("s2_denied", False)):
        with tempfile.TemporaryDirectory() as tmp:
            events, created = asyncio.run(run_confirmation_flow(Path(tmp), confirmed=confirmed))
        assert created == int(confirmed)
        target = FIXTURES_DIR / f"{name}.json"
        target.write_text(json.dumps(events, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    _record()
