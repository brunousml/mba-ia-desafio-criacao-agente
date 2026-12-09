"""Run the paid-reservation confirmation flow through a real ADK Runner.

Used by the integration test and to (re)record tests/fixtures/eventos:

    uv run python tests/confirmation_flow.py
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path
from typing import Any

from fake_model import ScriptedLlm, call
from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.runners import Runner
from google.genai import types

from aurora.application.use_cases.restore_data import RestoreCondominiumData
from aurora.infrastructure.adk.session_service import create_session_service
from aurora.infrastructure.adk.tools import build_reservation_tools
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "eventos"
CONFIRMATION_CALL = "adk_request_confirmation"


async def run_confirmation_flow(
    work_dir: Path, *, confirmed: bool
) -> tuple[list[dict[str, Any]], int]:
    """Request a paid reservation, answer it, and return (events, rows created for 101)."""
    repo = SqlAlchemyCondominiumRepository(work_dir / "condominio.db")
    try:
        RestoreCondominiumData(repo, JsonSeedDataSource()).execute()
        before = len(repo.list_active_reservations("101"))
        model = ScriptedLlm(
            script=[
                call("transfer_to_agent", agent_name="reservas"),
                call("reserve_area", area="salao-de-festas", date="2030-04-20"),
            ]
        )
        specialist = LlmAgent(
            name="reservas",
            model=model,
            tools=[build_reservation_tools(repo).reserve_area],
        )
        root = LlmAgent(name="aurora", model=model, sub_agents=[specialist])
        service = create_session_service(work_dir / "sessoes.db")
        runner = Runner(app=App(name="aurora", root_agent=root), session_service=service)
        session = await service.create_session(
            app_name="aurora", user_id="morador", state={"apartamento": "101"}
        )

        async def send(part: types.Part) -> None:
            message = types.Content(role="user", parts=[part])
            async for _ in runner.run_async(
                user_id="morador", session_id=session.id, new_message=message
            ):
                pass

        async def events() -> list[Any]:
            stored = await service.get_session(
                app_name="aurora", user_id="morador", session_id=session.id
            )
            assert stored is not None
            return stored.events

        await send(types.Part(text="Reserve o salão de festas para 2030-04-20."))
        pending = [
            fc
            for event in await events()
            for fc in event.get_function_calls()
            if fc.name == CONFIRMATION_CALL
        ]
        assert len(pending) == 1
        assert len(repo.list_active_reservations("101")) == before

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
        return dumped, len(repo.list_active_reservations("101")) - before
    finally:
        repo.dispose()


def _record() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    for name, confirmed in (("s1_aprovado", True), ("s2_negado", False)):
        with tempfile.TemporaryDirectory() as tmp:
            events, created = asyncio.run(run_confirmation_flow(Path(tmp), confirmed=confirmed))
        assert created == int(confirmed)
        target = FIXTURES_DIR / f"{name}.json"
        target.write_text(json.dumps(events, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    _record()
