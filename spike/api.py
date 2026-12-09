"""Minimal FastAPI app and confirmation helpers for the spike."""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from google.adk.apps import App, ResumabilityConfig
from google.adk.events.event import Event
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.genai import types
from pydantic import BaseModel

from spike.agents import build_agents, list_test_reservations

REQUEST_CONFIRMATION_NAME = "adk_request_confirmation"


@dataclass(frozen=True)
class PendingRequest:
    id: str
    action: str
    args: dict[str, Any]
    hint: str
    invocation_id: str | None


def list_pending(events: list[Event]) -> list[PendingRequest]:
    """Return only the unanswered confirmation requests found in the session events."""
    requests: dict[str, PendingRequest] = {}
    answered: set[str] = set()

    for ev in events:
        for fc in ev.get_function_calls():
            if fc.name == REQUEST_CONFIRMATION_NAME and fc.id:
                args = fc.args or {}
                orig = args.get("originalFunctionCall") or {}
                tc = args.get("toolConfirmation") or {}
                requests[fc.id] = PendingRequest(
                    id=fc.id,
                    action=orig.get("name", ""),
                    args=orig.get("args") or {},
                    hint=tc.get("hint", ""),
                    invocation_id=ev.invocation_id,
                )
        for fr in ev.get_function_responses():
            if fr.name == REQUEST_CONFIRMATION_NAME and fr.id:
                answered.add(fr.id)

    return [p for pid, p in requests.items() if pid not in answered]


def build_confirmation_response(confirmation_id: str, confirmed: bool) -> types.Content:
    """Build the Content(role='user') message carrying the FunctionResponse for ADK."""
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=confirmation_id,
                    name=REQUEST_CONFIRMATION_NAME,
                    response={"confirmed": confirmed},
                )
            )
        ],
    )


def prepare_sqlite_wal(db_path: Path) -> None:
    """Enable WAL on the SQLite file before ADK opens it."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path, timeout=5.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.commit()


class CreateSessionRequest(BaseModel):
    apartamento: str = "101"


class MessageRequest(BaseModel):
    mensagem: str


class ConfirmationRequest(BaseModel):
    id: str
    confirmado: bool


def build_spike_app(
    *,
    model: Any,
    condominium_db: Path,
    sessions_db: Path,
    disallow_transfer: bool = True,
    is_resumable: bool = True,
    pass_invocation_id: bool = True,
    confirmation_mode: str = "require_confirmation",
) -> tuple[FastAPI, Runner, DatabaseSessionService, Any]:
    """Build the spike FastAPI app and Runner for one parameter combination."""
    prepare_sqlite_wal(sessions_db)
    db_url = f"sqlite+aiosqlite:///{sessions_db.resolve()}"
    session_service = DatabaseSessionService(
        db_url=db_url,
        connect_args={"timeout": 5},
    )

    root_agent, record_tool = build_agents(
        model=model,
        db_path=condominium_db,
        disallow_transfer=disallow_transfer,
        confirmation_mode=confirmation_mode,
    )

    resumability = ResumabilityConfig(is_resumable=is_resumable) if is_resumable else None
    adk_app = App(
        name="aurora_spike",
        root_agent=root_agent,
        resumability_config=resumability,
    )
    runner = Runner(app=adk_app, session_service=session_service)

    api = FastAPI(title="Aurora Spike")

    @api.post("/sessoes")
    async def create_session(req: CreateSessionRequest) -> dict[str, Any]:
        sid = str(uuid.uuid4())
        await session_service.create_session(
            app_name="aurora_spike",
            user_id=req.apartamento,
            session_id=sid,
            state={"apartment": req.apartamento},
        )
        return {"session_id": sid, "apartamento": req.apartamento}

    @api.post("/sessoes/{session_id}/mensagens")
    async def send_message(
        session_id: str, req: MessageRequest, user_id: str = "101"
    ) -> dict[str, Any]:
        content = types.Content(role="user", parts=[types.Part(text=req.mensagem)])
        texts: list[str] = []
        authors: list[str] = []
        async for ev in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content,
        ):
            authors.append(ev.author)
            if ev.content and ev.content.parts:
                for p in ev.content.parts:
                    if p.text:
                        texts.append(p.text)
        sess = await session_service.get_session(
            app_name="aurora_spike", user_id=user_id, session_id=session_id
        )
        pending = list_pending(sess.events if sess else [])
        return {
            "resposta": "\n".join(texts),
            "authors": authors,
            "confirmacoes_pendentes": [
                {"id": p.id, "acao": p.action, "args": p.args, "hint": p.hint} for p in pending
            ],
        }

    @api.post("/sessoes/{session_id}/confirmacoes")
    async def answer_confirmation(
        session_id: str, req: ConfirmationRequest, user_id: str = "101"
    ) -> dict[str, Any]:
        sess = await session_service.get_session(
            app_name="aurora_spike", user_id=user_id, session_id=session_id
        )
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found")

        pending = list_pending(sess.events)
        target = next((p for p in pending if p.id == req.id), None)
        if not target:
            raise HTTPException(status_code=409, detail="Confirmation is not pending")

        msg = build_confirmation_response(req.id, req.confirmado)
        kwargs: dict[str, Any] = {
            "user_id": user_id,
            "session_id": session_id,
            "new_message": msg,
        }
        if pass_invocation_id and target.invocation_id:
            kwargs["invocation_id"] = target.invocation_id

        texts: list[str] = []
        authors: list[str] = []
        async for ev in runner.run_async(**kwargs):
            authors.append(ev.author)
            if ev.content and ev.content.parts:
                for p in ev.content.parts:
                    if p.text:
                        texts.append(p.text)

        sess_after = await session_service.get_session(
            app_name="aurora_spike", user_id=user_id, session_id=session_id
        )
        pending_after = list_pending(sess_after.events if sess_after else [])
        return {
            "resposta": "\n".join(texts),
            "authors": authors,
            "confirmacoes_pendentes": [
                {"id": p.id, "acao": p.action, "args": p.args, "hint": p.hint} for p in pending_after
            ],
        }

    @api.get("/sessoes/{session_id}/eventos")
    async def get_events(session_id: str, user_id: str = "101") -> list[dict[str, Any]]:
        sess = await session_service.get_session(
            app_name="aurora_spike", user_id=user_id, session_id=session_id
        )
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found")
        return [ev.model_dump(mode="json", by_alias=True, exclude_none=True) for ev in sess.events]

    @api.get("/test-reservations")
    async def get_reservations() -> list[dict[str, Any]]:
        return list_test_reservations(condominium_db)

    return api, runner, session_service, record_tool
