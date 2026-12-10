"""FastAPI routes for health, verification, and conversation endpoints (Waves 1 & 4)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status

from aurora.application.use_cases.conversations import (
    CreateSession,
    GetSessionEvents,
    RespondConfirmation,
    SendMessage,
)
from aurora.application.use_cases.verification import (
    ListApartmentReservations,
    ListApartmentVisitors,
)
from aurora.domain.entities import ConversationTurn
from aurora.domain.exceptions import (
    ApartmentNotFoundError,
    ConfirmationNotPendingError,
    ModelUnavailableError,
    SessionNotFoundError,
)
from aurora.interfaces.http.schemas import (
    ConfirmActionRequest,
    ConversationResponse,
    CreateSessionRequest,
    CreateSessionResponse,
    HealthResponse,
    PendingConfirmationResponse,
    ReservationResponse,
    SendMessageRequest,
    VisitorResponse,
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


@router.get("/saude", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    """Return 200 only after lifespan initialization has completed (R7-08)."""
    if not getattr(request.app.state, "ready", False):
        raise HTTPException(status_code=503, detail="Service not ready")
    return HealthResponse(status="ok")


@router.get(
    "/apartamentos/{apartment}/reservas",
    response_model=list[ReservationResponse],
    response_model_by_alias=True,
)
def get_apartment_reservations(
    apartment: str,
    request: Request,
) -> list[ReservationResponse]:
    """Read active reservations for an apartment directly from SQLite (R7-06)."""
    use_case: ListApartmentReservations = request.app.state.list_apartment_reservations
    reservations = use_case.execute(apartment)
    return [
        ReservationResponse(code=res.code, area=res.area, date=res.date) for res in reservations
    ]


@router.get(
    "/apartamentos/{apartment}/visitantes",
    response_model=list[VisitorResponse],
    response_model_by_alias=True,
)
def get_apartment_visitors(
    apartment: str,
    request: Request,
) -> list[VisitorResponse]:
    """Read authorized visitors for an apartment directly from SQLite (R7-06)."""
    use_case: ListApartmentVisitors = request.app.state.list_apartment_visitors
    visitors = use_case.execute(apartment)
    return [VisitorResponse(name=vis.name, date=vis.date) for vis in visitors]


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
    try:
        session_id = await use_case.execute(payload.apartment)
    except ApartmentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Apartamento inexistente.",
        ) from exc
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
    try:
        turn = await use_case.execute(session_id, payload.text)
    except SessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sessão não encontrada.",
        ) from exc
    except ModelUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Modelo indisponível no momento. Tente de novo.",
        ) from exc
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
    try:
        turn = await use_case.execute(session_id, payload.id, payload.confirmed)
    except SessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sessão não encontrada.",
        ) from exc
    except ConfirmationNotPendingError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não existe confirmação pendente com esse id nesta sessão.",
        ) from exc
    except ModelUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Modelo indisponível no momento. Tente de novo.",
        ) from exc
    return _to_conversation_response(turn)


@router.get("/sessoes/{session_id}/eventos")
async def get_session_events(
    session_id: str,
    request: Request,
) -> list[dict[str, Any]]:
    """Return all recorded ADK events for a session in chronological order (R7-05)."""
    use_case: GetSessionEvents = request.app.state.get_session_events
    try:
        return await use_case.execute(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sessão não encontrada.",
        ) from exc
