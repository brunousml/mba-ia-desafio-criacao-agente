"""Domain exception to HTTP response handlers for the FastAPI application."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from aurora.domain.exceptions import (
    ApartmentNotFoundError,
    ConfirmationNotPendingError,
    ModelUnavailableError,
    SessionNotFoundError,
)


def register_exception_handlers(app: FastAPI) -> None:
    """Register HTTP exception handlers translating domain errors to API responses."""

    @app.exception_handler(ApartmentNotFoundError)
    async def handle_apartment_not_found(
        _request: Request,
        _exc: ApartmentNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": "Apartamento inexistente."},
        )

    @app.exception_handler(SessionNotFoundError)
    async def handle_session_not_found(
        _request: Request,
        _exc: SessionNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Sessão não encontrada."},
        )

    @app.exception_handler(ConfirmationNotPendingError)
    async def handle_confirmation_not_pending(
        _request: Request,
        _exc: ConfirmationNotPendingError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": "Não existe confirmação pendente com esse id nesta sessão."},
        )

    @app.exception_handler(ModelUnavailableError)
    async def handle_model_unavailable(
        _request: Request,
        _exc: ModelUnavailableError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Modelo indisponível no momento. Tente de novo."},
        )
