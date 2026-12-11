"""Conversation HTTP routes for sessions, messages, confirmations, and events."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, status

from aurora.application.use_cases.conversations import (
    CreateSession,
    GetSessionEvents,
    RespondConfirmation,
    SendMessage,
)
from aurora.domain.entities import ConversationTurn
from aurora.interfaces.http.schemas import (
    ConfirmActionRequest,
    ConversationResponse,
    CreateSessionRequest,
    CreateSessionResponse,
    PendingConfirmationResponse,
    SendMessageRequest,
)

router = APIRouter()


def _to_conversation_response(turn: ConversationTurn) -> ConversationResponse:
    return ConversationResponse(
        reply=turn.reply,
        pending_confirmations=[
            PendingConfirmationResponse(
                id=item.id,
                action=item.action,
                details=dict(item.details),
            )
            for item in turn.pending_confirmations
        ],
    )


@router.post(
    "/sessoes",
    status_code=status.HTTP_201_CREATED,
    response_model=CreateSessionResponse,
    response_model_by_alias=True,
)
async def create_session(
    payload: CreateSessionRequest,
    request: Request,
) -> CreateSessionResponse:
    """Create a conversation session bound to an existing apartment (R7-03, G2)."""
    use_case: CreateSession = request.app.state.create_session
    session_id = await use_case.execute(payload.apartment)
    return CreateSessionResponse(session_id=session_id)


@router.post(
    "/sessoes/{session_id}/mensagens",
    response_model=ConversationResponse,
    response_model_by_alias=True,
)
async def send_message(
    session_id: str,
    payload: SendMessageRequest,
    request: Request,
) -> ConversationResponse:
    """Send a resident text message and return the reply and pending confirmations (R7-04)."""
    use_case: SendMessage = request.app.state.send_message
    turn = await use_case.execute(session_id, payload.text)
    return _to_conversation_response(turn)


@router.post(
    "/sessoes/{session_id}/confirmacoes",
    response_model=ConversationResponse,
    response_model_by_alias=True,
)
async def respond_confirmation(
    session_id: str,
    payload: ConfirmActionRequest,
    request: Request,
) -> ConversationResponse:
    """Approve or reject a pending confirmation in the session (G1, R7-04)."""
    use_case: RespondConfirmation = request.app.state.respond_confirmation
    turn = await use_case.execute(session_id, payload.id, payload.confirmed)
    return _to_conversation_response(turn)


@router.get("/sessoes/{session_id}/eventos")
async def get_session_events(
    session_id: str,
    request: Request,
) -> list[dict[str, Any]]:
    """Return all recorded ADK events for a session in chronological order (R7-05)."""
    use_case: GetSessionEvents = request.app.state.get_session_events
    return await use_case.execute(session_id)
