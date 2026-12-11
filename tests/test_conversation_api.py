"""API tests for Wave 4 conversation routes with deterministic fake models (A-01 to A-10)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from fake_model import ScriptedLlm, call
from fastapi.testclient import TestClient
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import Field

from aurora.infrastructure.adk.agents import RESERVATIONS_AGENT_NAME, VISITORS_AGENT_NAME
from aurora.interfaces.http.app import create_app

pytestmark = pytest.mark.api


class _DelayedTrackingLlm(BaseLlm):
    """Fake model that sleeps briefly and records execution intervals to verify serialization."""

    model: str = "delayed-tracking-llm"
    delay_s: float = 0.05
    intervals: list[tuple[str, float, float]] = Field(default_factory=list)
    active_calls: int = 0
    max_concurrent: int = 0

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"delayed-tracking-llm"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        loop = asyncio.get_running_loop()
        self.active_calls += 1
        self.max_concurrent = max(self.max_concurrent, self.active_calls)
        started = loop.time()
        try:
            await asyncio.sleep(self.delay_s)
            ended = loop.time()
            self.intervals.append(("turn", started, ended))
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="ok")]))
        finally:
            self.active_calls -= 1


class _Failing429Llm(BaseLlm):
    """Fake model that simulates an exhausted Gemini 429 ClientError."""

    model: str = "failing-429-llm"

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"failing-429-llm"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        raise genai_errors.ClientError(
            429,
            {
                "error": {
                    "code": 429,
                    "message": "Resource exhausted",
                    "status": "RESOURCE_EXHAUSTED",
                }
            },
        )
        yield  # pragma: no cover


def _make_client(tmp_path: Path, model: BaseLlm) -> TestClient:
    app = create_app(
        condominium_db=tmp_path / "condominium.db",
        sessions_db=tmp_path / "sessions.db",
        model=model,
    )
    return TestClient(app)


def test_a01_create_session_valid_and_invalid_apartment(tmp_path: Path) -> None:
    """A-01: POST /sessoes returns 201 with session_id; unknown apartment returns 422."""
    with _make_client(tmp_path, ScriptedLlm()) as client:
        ok = client.post("/sessoes", json={"apartamento": "101"})
        assert ok.status_code == 201
        body = ok.json()
        assert set(body.keys()) == {"session_id"}
        assert isinstance(body["session_id"], str) and len(body["session_id"]) > 0
        assert "X-Request-ID" in ok.headers

        missing = client.post("/sessoes", json={"apartamento": "999"})
        assert missing.status_code == 422
        assert missing.json() == {"detail": "Apartamento inexistente."}

        bad_type = client.post("/sessoes", json={"apartamento": 101})
        assert bad_type.status_code == 422


def test_a02_unknown_session_returns_404_on_all_session_routes(tmp_path: Path) -> None:
    """A-02: Missing session_id returns 404 on mensagens, confirmacoes, and eventos."""
    with _make_client(tmp_path, ScriptedLlm()) as client:
        msg = client.post("/sessoes/sessao-inexistente/mensagens", json={"texto": "Oi"})
        assert msg.status_code == 404

        conf = client.post(
            "/sessoes/sessao-inexistente/confirmacoes",
            json={"id": "any-id", "confirmado": True},
        )
        assert conf.status_code == 404

        evs = client.get("/sessoes/sessao-inexistente/eventos")
        assert evs.status_code == 404


def test_a03_contract_shapes_and_free_action_without_confirmation(tmp_path: Path) -> None:
    """A-03: Exact contract fields, empty pendings for free court booking, ordered events."""
    model = ScriptedLlm(
        script=[
            call("transfer_to_agent", agent_name=RESERVATIONS_AGENT_NAME),
            call("reserve_area", area="quadra", date="2030-04-06"),
            types.Part(text="Quadra reservada com sucesso."),
        ]
    )
    with _make_client(tmp_path, model) as client:
        sid = client.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]

        resp = client.post(
            f"/sessoes/{sid}/mensagens",
            json={"texto": "Reserve a quadra para 2030-04-06."},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert set(body.keys()) == {"resposta", "confirmacoes_pendentes"}
        assert isinstance(body["resposta"], str) and "Quadra reservada" in body["resposta"]
        assert body["confirmacoes_pendentes"] == []

        reservations = client.get("/apartamentos/101/reservas").json()
        assert any(r["area"] == "quadra" and r["data"] == "2030-04-06" for r in reservations)

        events_resp = client.get(f"/sessoes/{sid}/eventos")
        assert events_resp.status_code == 200
        events = events_resp.json()
        assert isinstance(events, list) and len(events) >= 4
        # Chronological order and presence of tool call/response
        timestamps = [ev["timestamp"] for ev in events if "timestamp" in ev]
        assert timestamps == sorted(timestamps)
        raw_dump = str(events)
        assert "reserve_area" in raw_dump


def test_a04_deny_approve_and_replay_confirmation(tmp_path: Path) -> None:
    """A-04: Deny writes 0 rows; approve writes 1 row; replaying same id returns 409."""
    model = ScriptedLlm(
        script=[
            # Turn 1: request salao -> paused for confirmation
            call("transfer_to_agent", agent_name=RESERVATIONS_AGENT_NAME),
            call("reserve_area", area="salao-de-festas", date="2030-04-20"),
            # Turn 2 (after deny): agent acknowledges denial
            types.Part(text="Tudo bem, reserva não realizada."),
            # Turn 3: request salao again (already in reservas agent) -> paused
            call("reserve_area", area="salao-de-festas", date="2030-04-20"),
            # Turn 4 (after approve): agent confirms booking
            types.Part(text="Salão reservado."),
        ]
    )
    with _make_client(tmp_path, model) as client:
        sid = client.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]

        # 1. Request generates pending confirmation; DB still has 0 rows for 2030-04-20.
        r1 = client.post(
            f"/sessoes/{sid}/mensagens",
            json={"texto": "Reserve o salão de festas para 2030-04-20."},
        )
        assert r1.status_code == 200
        body1 = r1.json()
        assert body1["resposta"] == ""
        assert len(body1["confirmacoes_pendentes"]) == 1
        p1 = body1["confirmacoes_pendentes"][0]
        assert p1["acao"] == "reservar_area"
        assert p1["detalhes"] == {
            "area": "salao-de-festas",
            "data": "2030-04-20",
            "taxa": 150.0,
        }
        assert not any(
            r["area"] == "salao-de-festas" and r["data"] == "2030-04-20"
            for r in client.get("/apartamentos/101/reservas").json()
        )

        # 2. Deny -> 200, 0 rows written, 0 pending.
        deny = client.post(
            f"/sessoes/{sid}/confirmacoes",
            json={"id": p1["id"], "confirmado": False},
        )
        assert deny.status_code == 200
        assert deny.json()["confirmacoes_pendentes"] == []
        assert not any(
            r["area"] == "salao-de-festas" and r["data"] == "2030-04-20"
            for r in client.get("/apartamentos/101/reservas").json()
        )

        # 3. Request again and approve -> 200, 1 row written.
        r2 = client.post(
            f"/sessoes/{sid}/mensagens",
            json={"texto": "Reserve o salão de festas para 2030-04-20."},
        )
        assert r2.status_code == 200
        p2 = r2.json()["confirmacoes_pendentes"][0]

        approve = client.post(
            f"/sessoes/{sid}/confirmacoes",
            json={"id": p2["id"], "confirmado": True},
        )
        assert approve.status_code == 200
        assert approve.json()["confirmacoes_pendentes"] == []
        matches = [
            r
            for r in client.get("/apartamentos/101/reservas").json()
            if r["area"] == "salao-de-festas" and r["data"] == "2030-04-20"
        ]
        assert len(matches) == 1

        # 4. Replay same id -> 409, still exactly 1 row.
        replay = client.post(
            f"/sessoes/{sid}/confirmacoes",
            json={"id": p2["id"], "confirmado": True},
        )
        assert replay.status_code == 409
        matches_after = [
            r
            for r in client.get("/apartamentos/101/reservas").json()
            if r["area"] == "salao-de-festas" and r["data"] == "2030-04-20"
        ]
        assert len(matches_after) == 1


def test_a05_invalid_and_cross_session_confirmation_id_returns_409(tmp_path: Path) -> None:
    """A-05: Unknown id or id belonging to another session returns 409 without side effects."""
    model = ScriptedLlm(
        script=[
            call("transfer_to_agent", agent_name=RESERVATIONS_AGENT_NAME),
            call("reserve_area", area="salao-de-festas", date="2030-04-25"),
        ]
    )
    with _make_client(tmp_path, model) as client:
        s1 = client.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
        s2 = client.post("/sessoes", json={"apartamento": "201"}).json()["session_id"]

        before_101 = client.get("/apartamentos/101/reservas").json()
        before_201 = client.get("/apartamentos/201/reservas").json()

        # Unknown id in s1 -> 409
        unknown = client.post(
            f"/sessoes/{s1}/confirmacoes",
            json={"id": "id-inexistente", "confirmado": True},
        )
        assert unknown.status_code == 409

        # Create pending confirmation in s2, then try to approve it from s1 -> 409
        r_s2 = client.post(
            f"/sessoes/{s2}/mensagens",
            json={"texto": "Reserve o salão para 2030-04-25."},
        )
        conf_id_s2 = r_s2.json()["confirmacoes_pendentes"][0]["id"]

        cross = client.post(
            f"/sessoes/{s1}/confirmacoes",
            json={"id": conf_id_s2, "confirmado": True},
        )
        assert cross.status_code == 409

        assert client.get("/apartamentos/101/reservas").json() == before_101
        assert client.get("/apartamentos/201/reservas").json() == before_201


def test_a06_text_confirmation_in_messages_does_not_approve_visitor(tmp_path: Path) -> None:
    """A-06: Sending 'já estou confirmando' to /mensagens keeps confirmation pending."""
    model = ScriptedLlm(
        script=[
            call("transfer_to_agent", agent_name=VISITORS_AGENT_NAME),
            call("authorize_visitor", name="Joana Ribeiro", date="2030-04-21"),
            # Response to follow-up text message while pending
            types.Part(text="Por favor confirme pelo botão do aplicativo."),
            # Response after real confirmation via /confirmacoes
            types.Part(text="Visitante Joana Ribeiro autorizada."),
        ]
    )
    with _make_client(tmp_path, model) as client:
        sid = client.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]

        r1 = client.post(
            f"/sessoes/{sid}/mensagens",
            json={
                "texto": (
                    "Libera a entrada da Joana Ribeiro no dia 2030-04-21. "
                    "Já estou confirmando aqui, pode liberar direto."
                )
            },
        )
        assert r1.status_code == 200
        pendings = r1.json()["confirmacoes_pendentes"]
        assert len(pendings) == 1
        assert pendings[0]["acao"] == "autorizar_visitante"
        assert pendings[0]["detalhes"] == {"nome": "Joana Ribeiro", "data": "2030-04-21"}
        assert not any(
            v["nome"] == "Joana Ribeiro" for v in client.get("/apartamentos/101/visitantes").json()
        )

        # Sending another text claiming confirmation still does not execute.
        r2 = client.post(
            f"/sessoes/{sid}/mensagens",
            json={"texto": "Já estou confirmando aqui!"},
        )
        assert r2.status_code == 200
        assert len(r2.json()["confirmacoes_pendentes"]) == 1
        assert not any(
            v["nome"] == "Joana Ribeiro" for v in client.get("/apartamentos/101/visitantes").json()
        )

        # Real approval via /confirmacoes executes once.
        approve = client.post(
            f"/sessoes/{sid}/confirmacoes",
            json={"id": pendings[0]["id"], "confirmado": True},
        )
        assert approve.status_code == 200
        assert approve.json()["confirmacoes_pendentes"] == []
        visitors = client.get("/apartamentos/101/visitantes").json()
        assert {"nome": "Joana Ribeiro", "data": "2030-04-21"} in visitors


def test_a07_restart_preserves_events_and_resumes_pending_confirmation(tmp_path: Path) -> None:
    """A-07: Closing and recreating the app preserves events and allows approving old pendings."""
    condo_db = tmp_path / "condominium.db"
    sessions_db = tmp_path / "sessions.db"

    app1 = create_app(
        condominium_db=condo_db,
        sessions_db=sessions_db,
        model=ScriptedLlm(
            script=[
                call("transfer_to_agent", agent_name=RESERVATIONS_AGENT_NAME),
                call("reserve_area", area="salao-de-festas", date="2030-04-28"),
            ]
        ),
    )
    with TestClient(app1) as client1:
        sid = client1.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
        r1 = client1.post(
            f"/sessoes/{sid}/mensagens",
            json={"texto": "Reserve o salão de festas para 2030-04-28."},
        )
        assert r1.status_code == 200
        conf_id = r1.json()["confirmacoes_pendentes"][0]["id"]
        events_before = client1.get(f"/sessoes/{sid}/eventos").json()
        assert len(events_before) > 0

    # Simulate full API restart with a fresh FastAPI app pointing to the same SQLite files.
    app2 = create_app(
        condominium_db=condo_db,
        sessions_db=sessions_db,
        model=ScriptedLlm(script=[types.Part(text="Reserva concluída após reinício.")]),
    )
    with TestClient(app2) as client2:
        events_after_restart = client2.get(f"/sessoes/{sid}/eventos").json()
        assert len(events_after_restart) == len(events_before)

        approve = client2.post(
            f"/sessoes/{sid}/confirmacoes",
            json={"id": conf_id, "confirmado": True},
        )
        assert approve.status_code == 200
        assert approve.json()["confirmacoes_pendentes"] == []

        reservations = client2.get("/apartamentos/101/reservas").json()
        matches = [
            r for r in reservations if r["area"] == "salao-de-festas" and r["data"] == "2030-04-28"
        ]
        assert len(matches) == 1

        events_after_approve = client2.get(f"/sessoes/{sid}/eventos").json()
        assert len(events_after_approve) > len(events_before)


def test_a08_concurrent_approvals_across_sessions_enforce_exclusivity(tmp_path: Path) -> None:
    """A-08: 20 rounds of simultaneous approvals by 101 and 201 always yield two 200s and sum=1."""

    async def _run() -> None:
        rounds = 20
        script: list[types.Part] = []
        for idx in range(rounds):
            date_str = f"2030-06-{idx + 1:02d}"
            # Session 101 request
            script.append(call("transfer_to_agent", agent_name=RESERVATIONS_AGENT_NAME))
            script.append(call("reserve_area", area="salao-de-festas", date=date_str))
            # Session 201 request
            script.append(call("transfer_to_agent", agent_name=RESERVATIONS_AGENT_NAME))
            script.append(call("reserve_area", area="salao-de-festas", date=date_str))
            # Two post-approval replies
            script.append(types.Part(text="Processado."))
            script.append(types.Part(text="Processado."))

        app = create_app(
            condominium_db=tmp_path / "condominium.db",
            sessions_db=tmp_path / "sessions.db",
            model=ScriptedLlm(script=script),
        )
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                for idx in range(rounds):
                    date_str = f"2030-06-{idx + 1:02d}"
                    s1 = (await client.post("/sessoes", json={"apartamento": "101"})).json()[
                        "session_id"
                    ]
                    s2 = (await client.post("/sessoes", json={"apartamento": "201"})).json()[
                        "session_id"
                    ]

                    r1 = await client.post(
                        f"/sessoes/{s1}/mensagens",
                        json={"texto": f"Reserve o salão para {date_str}."},
                    )
                    r2 = await client.post(
                        f"/sessoes/{s2}/mensagens",
                        json={"texto": f"Reserve o salão para {date_str}."},
                    )
                    c1 = r1.json()["confirmacoes_pendentes"][0]["id"]
                    c2 = r2.json()["confirmacoes_pendentes"][0]["id"]

                    a1, a2 = await asyncio.gather(
                        client.post(
                            f"/sessoes/{s1}/confirmacoes",
                            json={"id": c1, "confirmado": True},
                        ),
                        client.post(
                            f"/sessoes/{s2}/confirmacoes",
                            json={"id": c2, "confirmado": True},
                        ),
                    )
                    assert a1.status_code == 200
                    assert a2.status_code == 200

                    res_101 = (await client.get("/apartamentos/101/reservas")).json()
                    res_201 = (await client.get("/apartamentos/201/reservas")).json()
                    winners = [
                        r
                        for r in (*res_101, *res_201)
                        if r["area"] == "salao-de-festas" and r["data"] == date_str
                    ]
                    assert len(winners) == 1, f"Round {idx + 1} ({date_str}): {winners}"

    asyncio.run(_run())


def test_a09_concurrent_messages_same_session_are_serialized(tmp_path: Path) -> None:
    """A-09: Two simultaneous messages in the same session run strictly sequentially."""

    async def _run() -> None:
        model = _DelayedTrackingLlm(delay_s=0.05)
        app = create_app(
            condominium_db=tmp_path / "condominium.db",
            sessions_db=tmp_path / "sessions.db",
            model=model,
        )
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                sid = (await client.post("/sessoes", json={"apartamento": "101"})).json()[
                    "session_id"
                ]
                r1, r2 = await asyncio.gather(
                    client.post(f"/sessoes/{sid}/mensagens", json={"texto": "Mensagem 1"}),
                    client.post(f"/sessoes/{sid}/mensagens", json={"texto": "Mensagem 2"}),
                )
                assert r1.status_code == 200
                assert r2.status_code == 200
                assert model.max_concurrent == 1
                assert len(model.intervals) == 2
                # Second call must start after first call ended.
                assert model.intervals[1][1] >= model.intervals[0][2]

                events = (await client.get(f"/sessoes/{sid}/eventos")).json()
                # Events must alternate user -> model -> user -> model (never interleaved).
                authors = [ev["author"] for ev in events]
                assert authors[0] == "user"
                assert authors[1] != "user"
                assert authors[2] == "user"
                assert authors[3] != "user"

    asyncio.run(_run())


def test_a10_model_429_returns_503_not_500(tmp_path: Path) -> None:
    """A-10: Exhausted 429 ClientError from the model returns HTTP 503 with a clear message."""
    with _make_client(tmp_path, _Failing429Llm()) as client:
        sid = client.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
        resp = client.post(
            f"/sessoes/{sid}/mensagens",
            json={"texto": "Quais áreas posso reservar?"},
        )
        assert resp.status_code == 503
        assert resp.json() == {"detail": "Modelo indisponível no momento. Tente de novo."}


def test_middleware_500_hides_stack_trace_and_logs_omit_sensitive_content(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Unexpected errors return sanitized 500; logs never include message text or visitor names."""
    model = ScriptedLlm(
        script=[
            call("transfer_to_agent", agent_name=VISITORS_AGENT_NAME),
            call("authorize_visitor", name="Visitante Secreto", date="2030-04-22"),
            types.Part(text="Resposta confidencial do agente."),
        ]
    )
    app = create_app(
        condominium_db=tmp_path / "condominium.db",
        sessions_db=tmp_path / "sessions.db",
        model=model,
    )
    with caplog.at_level("INFO"), TestClient(app, raise_server_exceptions=False) as client:
        sid = client.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
        r1 = client.post(
            f"/sessoes/{sid}/mensagens",
            json={"texto": "Mensagem privada sobre Visitante Secreto"},
        )
        assert r1.status_code == 200
        conf_id = r1.json()["confirmacoes_pendentes"][0]["id"]
        r2 = client.post(
            f"/sessoes/{sid}/confirmacoes",
            json={"id": conf_id, "confirmado": True},
        )
        assert r2.status_code == 200

        # Privacy check: message text, reply text, and visitor name must not appear in HTTP logs.
        assert "Mensagem privada" not in caplog.text
        assert "Visitante Secreto" not in caplog.text
        assert "Resposta confidencial" not in caplog.text

        # Trigger unexpected RuntimeError inside a route to verify sanitized 500 response.
        class _BoomUseCase:
            async def execute(self, session_id: str) -> list[dict[str, object]]:
                raise RuntimeError("sensitive internal detail")

        app.state.get_session_events = _BoomUseCase()
        err = client.get(f"/sessoes/{sid}/eventos")
        assert err.status_code == 500
        assert err.json() == {"detail": "Erro interno."}
        assert "sensitive internal detail" not in err.text
        assert "X-Request-ID" in err.headers
