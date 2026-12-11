"""Static and integration tests for Wave 3 agents and ADK runtime (C-06, C-07, I-13)."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

import pytest
from fake_model import ScriptedLlm, call
from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool
from google.adk.tools.agent_tool import AgentTool
from google.genai import types

from aurora.application.use_cases.regulation import SearchRegulation
from aurora.application.use_cases.restore_data import RestoreCondominiumData
from aurora.infrastructure.adk.agents import (
    REGULATION_AGENT_NAME,
    RESERVATIONS_AGENT_NAME,
    ROOT_AGENT_NAME,
    VISITORS_AGENT_NAME,
)
from aurora.infrastructure.adk.runtime import APP_NAME, AuroraRuntime, create_runtime
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import JsonSeedDataSource
from aurora.infrastructure.regulation.bm25_search import Bm25RegulationRepository
from aurora.infrastructure.regulation.markdown_parser import load_regulation_index

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REGULATION_PATH = PROJECT_ROOT / "dados" / "regulamento.md"
CONFIRMATION_CALL = "adk_request_confirmation"


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _build_test_runtime(
    work_dir: Path,
    *,
    model: ScriptedLlm,
    seed: bool = False,
) -> tuple[AuroraRuntime, SqlAlchemyCondominiumRepository]:
    repo = SqlAlchemyCondominiumRepository(work_dir / "condominium.db")
    if seed:
        RestoreCondominiumData(repo, JsonSeedDataSource(PROJECT_ROOT / "dados")).execute()
    regulation_index = load_regulation_index(REGULATION_PATH)
    regulation_search = SearchRegulation(Bm25RegulationRepository(regulation_index))
    runtime = create_runtime(
        model=model,
        condominium_repository=repo,
        regulation_search=regulation_search,
        sessions_db=work_dir / "sessions.db",
    )
    return runtime, repo


async def _send_part(
    runtime: AuroraRuntime,
    *,
    session_id: str,
    part: types.Part,
    user_id: str = "resident",
) -> list[Any]:
    message = types.Content(role="user", parts=[part])
    collected: list[Any] = []
    async for event in runtime.runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=message,
    ):
        collected.append(event)
    return collected


@pytest.mark.static
def test_c06_root_and_specialists_topology_and_no_data_tools(tmp_path: Path) -> None:
    """C-06: Root has >= 2 specialists, zero data tools (R1-03), and C4 transfer settings."""
    runtime, repo = _build_test_runtime(tmp_path, model=ScriptedLlm())
    try:
        root = runtime.root_agent
        assert root.name == ROOT_AGENT_NAME
        assert runtime.app.name == APP_NAME
        assert runtime.app.resumability_config is None

        sub_agents = [agent for agent in root.sub_agents if isinstance(agent, LlmAgent)]
        agent_tools = [tool for tool in root.tools if isinstance(tool, AgentTool)]
        non_agent_tools = [tool for tool in root.tools if not isinstance(tool, AgentTool)]

        # R1-03: Root agent must not have any data tools directly attached.
        assert non_agent_tools == [], f"Unexpected root tools: {non_agent_tools}"

        # R1-01: At least two specialists across sub_agents and AgentTools.
        assert len(sub_agents) + len(agent_tools) >= 2
        assert {agent.name for agent in sub_agents} == {
            RESERVATIONS_AGENT_NAME,
            VISITORS_AGENT_NAME,
        }
        assert {tool.agent.name for tool in agent_tools} == {REGULATION_AGENT_NAME}
        assert {tool.name for tool in agent_tools} == {REGULATION_AGENT_NAME}

        # Spike C4: transfer locks must stay disabled on sub_agent specialists.
        by_name = {agent.name: agent for agent in sub_agents}
        for specialist in by_name.values():
            assert specialist.disallow_transfer_to_parent is False
            assert specialist.disallow_transfer_to_peers is False

        reservation_tool_names = {
            tool.name
            for tool in by_name[RESERVATIONS_AGENT_NAME].tools
            if isinstance(tool, FunctionTool)
        }
        assert reservation_tool_names == {
            "list_areas",
            "check_availability",
            "reserve_area",
            "cancel_reservation",
            "list_my_reservations",
        }

        visitor_tool_names = {
            tool.name
            for tool in by_name[VISITORS_AGENT_NAME].tools
            if isinstance(tool, FunctionTool)
        }
        assert visitor_tool_names == {"authorize_visitor", "list_my_visitors"}

        regulation_agent = agent_tools[0].agent
        assert isinstance(regulation_agent, LlmAgent)
        regulation_tool_names = {
            tool.name for tool in regulation_agent.tools if isinstance(tool, FunctionTool)
        }
        assert regulation_tool_names == {"search_regulation"}
    finally:
        asyncio.run(runtime.close())
        repo.dispose()


@pytest.mark.static
def test_c07_root_instruction_contains_no_regulation_text(tmp_path: Path) -> None:
    """C-07: Root instruction must not contain any regulation article or 40-char excerpt (G4-04)."""
    runtime, repo = _build_test_runtime(tmp_path, model=ScriptedLlm())
    try:
        root_instruction = runtime.root_agent.instruction
        assert isinstance(root_instruction, str)
        normalized_instruction = _normalize_text(root_instruction)
        assert normalized_instruction

        regulation_index = load_regulation_index(REGULATION_PATH)
        assert regulation_index.total_articles == 96

        window = 40
        for chapter in regulation_index.chapters:
            for article in chapter.articles:
                normalized_article = _normalize_text(article.text)
                assert normalized_article not in normalized_instruction, (
                    f"Root instruction embeds full text of Art. {article.number}"
                )
                for start in range(0, max(0, len(normalized_article) - window + 1)):
                    excerpt = normalized_article[start : start + window]
                    assert excerpt not in normalized_instruction, (
                        f"Root instruction embeds 40-char excerpt from Art. {article.number}: "
                        f"{excerpt!r}"
                    )
    finally:
        asyncio.run(runtime.close())
        repo.dispose()


@pytest.mark.integration
def test_i13_runtime_persists_state_events_and_apartment_across_restart(tmp_path: Path) -> None:
    """I-13: State, events, and tool apartment isolation survive recreating Runtime and store."""

    async def _run() -> None:
        first_model = ScriptedLlm(
            script=[
                call("transfer_to_agent", agent_name=RESERVATIONS_AGENT_NAME),
                call("list_my_reservations"),
                types.Part(text="Você tem uma reserva ativa."),
            ]
        )
        runtime_1, repo_1 = _build_test_runtime(tmp_path, model=first_model, seed=True)
        try:
            session = await runtime_1.session_service.create_session(
                app_name=APP_NAME,
                user_id="resident",
                state={"apartment": "101"},
            )
            await _send_part(
                runtime_1,
                session_id=session.id,
                part=types.Part(text="Quais são as minhas reservas?"),
            )
            stored_before = await runtime_1.session_service.get_session(
                app_name=APP_NAME,
                user_id="resident",
                session_id=session.id,
            )
            assert stored_before is not None
            assert stored_before.state["apartment"] == "101"
            event_ids_before = [event.id for event in stored_before.events]
            assert len(event_ids_before) > 0
        finally:
            await runtime_1.close()
            repo_1.dispose()

        second_model = ScriptedLlm(
            script=[
                call("list_my_reservations"),
                types.Part(text="Listagem após reinício concluída."),
            ]
        )
        runtime_2, repo_2 = _build_test_runtime(tmp_path, model=second_model, seed=False)
        try:
            stored_after_restart = await runtime_2.session_service.get_session(
                app_name=APP_NAME,
                user_id="resident",
                session_id=session.id,
            )
            assert stored_after_restart is not None
            assert stored_after_restart.state == {"apartment": "101"}
            assert [event.id for event in stored_after_restart.events] == event_ids_before

            new_events = await _send_part(
                runtime_2,
                session_id=session.id,
                part=types.Part(text="Liste minhas reservas novamente."),
            )
            tool_responses = [
                fr.response
                for event in new_events
                for fr in event.get_function_responses()
                if fr.name == "list_my_reservations"
            ]
            assert len(tool_responses) == 1
            assert tool_responses[0]["status"] == "ok"
            expected_codes = {item.code for item in repo_2.list_active_reservations("101")}
            returned_codes = {item["code"] for item in tool_responses[0]["reservations"]}
            assert returned_codes == expected_codes
            assert len(returned_codes) > 0
        finally:
            await runtime_2.close()
            repo_2.dispose()

    asyncio.run(_run())


@pytest.mark.integration
def test_runtime_regulation_agent_tool_isolates_parent_events(tmp_path: Path) -> None:
    """G4: AgentTool runs search_regulation in a child context without polluting parent events."""

    async def _run() -> None:
        model = ScriptedLlm(
            script=[
                call(REGULATION_AGENT_NAME, request="Qual o horário da piscina?"),
                call("search_regulation", query="horário da piscina"),
                types.Part(text="Segundo o Art. 22, a piscina funciona das 7h às 22h."),
                types.Part(text="A piscina funciona das 7h às 22h (Art. 22)."),
            ]
        )
        runtime, repo = _build_test_runtime(tmp_path, model=model, seed=True)
        try:
            session = await runtime.session_service.create_session(
                app_name=APP_NAME,
                user_id="resident",
                state={"apartment": "101"},
            )
            emitted = await _send_part(
                runtime,
                session_id=session.id,
                part=types.Part(text="Qual o horário da piscina?"),
            )
            final_texts = [
                part.text
                for event in emitted
                if event.content and event.content.parts
                for part in event.content.parts
                if getattr(part, "text", None)
            ]
            assert any("Art. 22" in text for text in final_texts)

            stored = await runtime.session_service.get_session(
                app_name=APP_NAME,
                user_id="resident",
                session_id=session.id,
            )
            assert stored is not None
            parent_tool_calls = [
                fc.name for event in stored.events for fc in event.get_function_calls()
            ]
            assert REGULATION_AGENT_NAME in parent_tool_calls
            assert "search_regulation" not in parent_tool_calls
            serialized_events = " ".join(
                str(event.model_dump(mode="json", by_alias=True, exclude_none=True))
                for event in stored.events
            )
            assert "search_regulation" not in serialized_events
            assert "churrasqueira" not in serialized_events.casefold()
        finally:
            await runtime.close()
            repo.dispose()

    asyncio.run(_run())


@pytest.mark.integration
def test_runtime_confirmation_resumes_after_restart(tmp_path: Path) -> None:
    """G1 + G3: Paid reservation pauses for confirmation and resumes after full runtime restart."""

    async def _run() -> None:
        first_model = ScriptedLlm(
            script=[
                call("transfer_to_agent", agent_name=RESERVATIONS_AGENT_NAME),
                call("reserve_area", area="salao-de-festas", date="2030-04-20"),
            ]
        )
        runtime_1, repo_1 = _build_test_runtime(tmp_path, model=first_model, seed=True)
        try:
            before_count = len(repo_1.list_active_reservations("101"))
            session = await runtime_1.session_service.create_session(
                app_name=APP_NAME,
                user_id="resident",
                state={"apartment": "101"},
            )
            await _send_part(
                runtime_1,
                session_id=session.id,
                part=types.Part(text="Reserve o salão de festas para 2030-04-20."),
            )
            stored = await runtime_1.session_service.get_session(
                app_name=APP_NAME,
                user_id="resident",
                session_id=session.id,
            )
            assert stored is not None
            pending = [
                fc
                for event in stored.events
                for fc in event.get_function_calls()
                if fc.name == CONFIRMATION_CALL
            ]
            assert len(pending) == 1
            assert len(repo_1.list_active_reservations("101")) == before_count
            confirmation_id = pending[0].id
        finally:
            await runtime_1.close()
            repo_1.dispose()

        second_model = ScriptedLlm(
            script=[types.Part(text="Reserva confirmada para o apartamento 101.")]
        )
        runtime_2, repo_2 = _build_test_runtime(tmp_path, model=second_model, seed=False)
        try:
            await _send_part(
                runtime_2,
                session_id=session.id,
                part=types.Part(
                    function_response=types.FunctionResponse(
                        id=confirmation_id,
                        name=CONFIRMATION_CALL,
                        response={"confirmed": True},
                    )
                ),
            )
            after_reservations = repo_2.list_active_reservations("101")
            assert len(after_reservations) == before_count + 1
            assert any(
                r.area == "salao-de-festas" and r.date == "2030-04-20" for r in after_reservations
            )
        finally:
            await runtime_2.close()
            repo_2.dispose()

    asyncio.run(_run())


@pytest.mark.unit
def test_agents_package_lazy_root_agent_export(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lazy `root_agent` export works for `adk web` and rejects unknown attributes."""
    import aurora.infrastructure.adk.agents as agents_pkg
    import aurora.infrastructure.adk.agents.default_root_agent as default_root_agent_mod
    from aurora.infrastructure.config import Config

    with pytest.raises(AttributeError):
        _ = agents_pkg.non_existent_symbol

    cfg = Config(
        llm_provider="gemini",
        google_api_key="test-key",
        gemini_model="gemini-3.1-flash-lite-preview",
        ollama_model="qwen3.8:27b-mlx",
        ollama_api_base="http://localhost:11434",
        condominium_db=tmp_path / "condominium.db",
        sessions_db=tmp_path / "sessions.db",
        aurora_locale="pt-BR",
    )
    created_repos: list[SqlAlchemyCondominiumRepository] = []
    original_repo_cls = SqlAlchemyCondominiumRepository

    def _tracking_repo(db_path: Path) -> SqlAlchemyCondominiumRepository:
        repo = original_repo_cls(db_path)
        created_repos.append(repo)
        return repo

    monkeypatch.setattr("aurora.infrastructure.config.load_config", lambda: cfg)
    monkeypatch.setattr(
        "aurora.infrastructure.llm.factory.create_model", lambda _cfg: ScriptedLlm()
    )
    monkeypatch.setattr(
        "aurora.infrastructure.persistence.repository.SqlAlchemyCondominiumRepository",
        _tracking_repo,
    )
    monkeypatch.setattr(default_root_agent_mod, "_cached_root_agent", None)

    try:
        loaded = agents_pkg.root_agent
        assert isinstance(loaded, LlmAgent)
        assert loaded.name == ROOT_AGENT_NAME
        assert agents_pkg.root_agent is loaded
    finally:
        monkeypatch.setattr(default_root_agent_mod, "_cached_root_agent", None)
        for repo in created_repos:
            repo.dispose()


@pytest.mark.integration
def test_create_runtime_external_session_service_ownership_and_validation(tmp_path: Path) -> None:
    """Injected session_service does not require sessions_db and is not closed by runtime."""
    from aurora.infrastructure.adk.session_service import create_session_service

    repo = SqlAlchemyCondominiumRepository(tmp_path / "condominium.db")
    regulation_search = SearchRegulation(
        Bm25RegulationRepository(load_regulation_index(REGULATION_PATH))
    )

    with pytest.raises(ValueError, match=r"sessions_db.*session_service"):
        create_runtime(
            model=ScriptedLlm(),
            condominium_repository=repo,
            regulation_search=regulation_search,
        )

    async def _run() -> None:
        external_service = create_session_service(tmp_path / "external_sessions.db")
        runtime = create_runtime(
            model=ScriptedLlm(),
            condominium_repository=repo,
            regulation_search=regulation_search,
            session_service=external_service,
        )
        try:
            session = await external_service.create_session(
                app_name=APP_NAME,
                user_id="resident",
                state={"apartment": "101"},
            )
            await runtime.close()
            # External service remains usable after runtime.close().
            persisted = await external_service.get_session(
                app_name=APP_NAME,
                user_id="resident",
                session_id=session.id,
            )
            assert persisted is not None
            assert persisted.state == {"apartment": "101"}
        finally:
            await external_service.close()

    try:
        asyncio.run(_run())
    finally:
        repo.dispose()
