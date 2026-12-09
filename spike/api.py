"""API FastAPI mínima + helpers de confirmação para o spike."""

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

from spike.agentes import criar_agentes, listar_reservas_teste

REQUEST_CONFIRMATION_NAME = "adk_request_confirmation"


@dataclass(frozen=True)
class Pendencia:
    id: str
    acao: str
    args: dict[str, Any]
    hint: str
    invocation_id: str | None


def listar_pendencias(events: list[Event]) -> list[Pendencia]:
    """Lê os eventos da sessão e devolve apenas pedidos de confirmação sem resposta."""
    pedidos: dict[str, Pendencia] = {}
    respondidos: set[str] = set()

    for ev in events:
        for fc in ev.get_function_calls():
            if fc.name == REQUEST_CONFIRMATION_NAME and fc.id:
                args = fc.args or {}
                orig = args.get("originalFunctionCall") or {}
                tc = args.get("toolConfirmation") or {}
                pedidos[fc.id] = Pendencia(
                    id=fc.id,
                    acao=orig.get("name", ""),
                    args=orig.get("args") or {},
                    hint=tc.get("hint", ""),
                    invocation_id=ev.invocation_id,
                )
        for fr in ev.get_function_responses():
            if fr.name == REQUEST_CONFIRMATION_NAME and fr.id:
                respondidos.add(fr.id)

    return [p for pid, p in pedidos.items() if pid not in respondidos]


def montar_resposta_confirmacao(confirmacao_id: str, confirmado: bool) -> types.Content:
    """Monta a mensagem Content(role='user') com o FunctionResponse para o ADK."""
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=confirmacao_id,
                    name=REQUEST_CONFIRMATION_NAME,
                    response={"confirmed": confirmado},
                )
            )
        ],
    )


def preparar_wal_sqlite(db_path: Path) -> None:
    """Ativa WAL no arquivo SQLite antes de o ADK abri-lo."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path, timeout=5.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.commit()


class CriarSessaoReq(BaseModel):
    apartamento: str = "101"


class MensagemReq(BaseModel):
    mensagem: str


class ConfirmacaoReq(BaseModel):
    id: str
    confirmado: bool


def criar_app_spike(
    *,
    model: Any,
    condominio_db: Path,
    sessoes_db: Path,
    disallow_transfer: bool = True,
    is_resumable: bool = True,
    passar_invocation_id: bool = True,
    modo_confirmacao: str = "require_confirmation",
) -> tuple[FastAPI, Runner, DatabaseSessionService, Any]:
    """Constrói a API FastAPI e o Runner do spike para uma combinação de parâmetros."""
    preparar_wal_sqlite(sessoes_db)
    db_url = f"sqlite+aiosqlite:///{sessoes_db.resolve()}"
    session_service = DatabaseSessionService(
        db_url=db_url,
        connect_args={"timeout": 5},
    )

    principal, gravar_tool = criar_agentes(
        model=model,
        db_path=condominio_db,
        disallow_transfer=disallow_transfer,
        modo_confirmacao=modo_confirmacao,
    )

    resumability = ResumabilityConfig(is_resumable=is_resumable) if is_resumable else None
    adk_app = App(
        name="aurora_spike",
        root_agent=principal,
        resumability_config=resumability,
    )
    runner = Runner(app=adk_app, session_service=session_service)

    api = FastAPI(title="Aurora Spike")

    @api.post("/sessoes")
    async def criar_sessao(req: CriarSessaoReq) -> dict[str, Any]:
        sid = str(uuid.uuid4())
        await session_service.create_session(
            app_name="aurora_spike",
            user_id=req.apartamento,
            session_id=sid,
            state={"apartamento": req.apartamento},
        )
        return {"session_id": sid, "apartamento": req.apartamento}

    @api.post("/sessoes/{session_id}/mensagens")
    async def enviar_mensagem(session_id: str, req: MensagemReq, user_id: str = "101") -> dict[str, Any]:
        content = types.Content(role="user", parts=[types.Part(text=req.mensagem)])
        textos: list[str] = []
        autores: list[str] = []
        async for ev in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content,
        ):
            autores.append(ev.author)
            if ev.content and ev.content.parts:
                for p in ev.content.parts:
                    if p.text:
                        textos.append(p.text)
        sess = await session_service.get_session(
            app_name="aurora_spike", user_id=user_id, session_id=session_id
        )
        pendencias = listar_pendencias(sess.events if sess else [])
        return {
            "resposta": "\n".join(textos),
            "autores": autores,
            "confirmacoes_pendentes": [
                {"id": p.id, "acao": p.acao, "args": p.args, "hint": p.hint}
                for p in pendencias
            ],
        }

    @api.post("/sessoes/{session_id}/confirmacoes")
    async def responder_confirmacao(
        session_id: str, req: ConfirmacaoReq, user_id: str = "101"
    ) -> dict[str, Any]:
        sess = await session_service.get_session(
            app_name="aurora_spike", user_id=user_id, session_id=session_id
        )
        if not sess:
            raise HTTPException(status_code=404, detail="Sessao nao encontrada")

        pendencias = listar_pendencias(sess.events)
        alvo = next((p for p in pendencias if p.id == req.id), None)
        if not alvo:
            raise HTTPException(status_code=409, detail="Confirmacao nao esta pendente")

        msg = montar_resposta_confirmacao(req.id, req.confirmado)
        kwargs: dict[str, Any] = {
            "user_id": user_id,
            "session_id": session_id,
            "new_message": msg,
        }
        if passar_invocation_id and alvo.invocation_id:
            kwargs["invocation_id"] = alvo.invocation_id

        textos: list[str] = []
        autores: list[str] = []
        async for ev in runner.run_async(**kwargs):
            autores.append(ev.author)
            if ev.content and ev.content.parts:
                for p in ev.content.parts:
                    if p.text:
                        textos.append(p.text)

        sess_pos = await session_service.get_session(
            app_name="aurora_spike", user_id=user_id, session_id=session_id
        )
        pendencias_pos = listar_pendencias(sess_pos.events if sess_pos else [])
        return {
            "resposta": "\n".join(textos),
            "autores": autores,
            "confirmacoes_pendentes": [
                {"id": p.id, "acao": p.acao, "args": p.args, "hint": p.hint}
                for p in pendencias_pos
            ],
        }

    @api.get("/sessoes/{session_id}/eventos")
    async def obter_eventos(session_id: str, user_id: str = "101") -> list[dict[str, Any]]:
        sess = await session_service.get_session(
            app_name="aurora_spike", user_id=user_id, session_id=session_id
        )
        if not sess:
            raise HTTPException(status_code=404, detail="Sessao nao encontrada")
        return [ev.model_dump(mode="json", by_alias=True, exclude_none=True) for ev in sess.events]

    @api.get("/reservas-teste")
    async def obter_reservas() -> list[dict[str, Any]]:
        return listar_reservas_teste(condominio_db)

    return api, runner, session_service, gravar_tool
