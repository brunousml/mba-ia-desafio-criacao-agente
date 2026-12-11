"""FastAPI application factory and lifespan composition root."""

from __future__ import annotations

import logging
import os
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import google.adk
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from aurora.application.use_cases.conversations import (
    CreateSession,
    GetSessionEvents,
    RespondConfirmation,
    SendMessage,
)
from aurora.application.use_cases.regulation import SearchRegulation
from aurora.application.use_cases.restore_data import InitializeCondominiumData
from aurora.application.use_cases.verification import (
    ListApartmentReservations,
    ListApartmentVisitors,
)
from aurora.infrastructure.adk.runtime import AuroraRuntime, create_runtime
from aurora.infrastructure.adk.session_service import create_session_service
from aurora.infrastructure.config import Config, load_config
from aurora.infrastructure.i18n.loader import DEFAULT_LOCALE
from aurora.infrastructure.i18n.translator import get_translator
from aurora.infrastructure.llm.factory import create_model
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import (
    JsonSeedDataSource,
    resolve_data_dir,
)
from aurora.infrastructure.regulation.bm25_search import Bm25RegulationRepository
from aurora.infrastructure.regulation.markdown_parser import load_regulation_index
from aurora.interfaces.http.conversation_gateway import AdkConversationGateway
from aurora.interfaces.http.routes import router

logger = logging.getLogger(__name__)


def _resolve_db_paths(
    condominium_db: Path | None,
    sessions_db: Path | None,
    cfg: Config | None = None,
) -> tuple[Path, Path]:
    if cfg is not None:
        resolved_condo = condominium_db if condominium_db is not None else cfg.condominium_db
        resolved_sessions = sessions_db if sessions_db is not None else cfg.sessions_db
        return resolved_condo, resolved_sessions

    if condominium_db is not None and sessions_db is not None:
        return condominium_db, sessions_db

    load_dotenv()
    resolved_condo = (
        condominium_db
        if condominium_db is not None
        else Path(os.environ.get("CONDOMINIUM_DB", "").strip() or "var/condominium.db")
    )
    resolved_sessions = (
        sessions_db
        if sessions_db is not None
        else Path(os.environ.get("SESSIONS_DB", "").strip() or "var/sessions.db")
    )
    return resolved_condo, resolved_sessions


def create_app(
    *,
    condominium_db: Path | None = None,
    sessions_db: Path | None = None,
    data_dir: Path | None = None,
    model: Any | None = None,
    config: Config | None = None,
) -> FastAPI:
    """Create and wire the Residencial Aurora FastAPI application."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.ready = False
        repository: SqlAlchemyCondominiumRepository | None = None
        runtime: AuroraRuntime | None = None
        session_service = None
        try:
            active_config: Config | None = config
            if model is None:
                if active_config is None:
                    active_config = load_config()
                active_model = create_model(active_config)
                provider_name = active_config.llm_provider
                model_name = (
                    active_config.gemini_model
                    if provider_name == "gemini"
                    else active_config.ollama_model
                )
                locale = active_config.aurora_locale
            else:
                active_model = model
                provider_name = "injected"
                model_name = str(getattr(model, "model", type(model).__name__))
                locale = (
                    active_config.aurora_locale if active_config is not None else DEFAULT_LOCALE
                )

            resolved_condo, resolved_sessions = _resolve_db_paths(
                condominium_db,
                sessions_db,
                active_config,
            )
            resolved_data = resolve_data_dir(data_dir)

            repository = SqlAlchemyCondominiumRepository(resolved_condo)
            seed_source = JsonSeedDataSource(resolved_data)
            seeded = InitializeCondominiumData(repository, seed_source).execute()

            regulation_index = load_regulation_index(resolved_data / "regulamento.md")
            regulation_repo = Bm25RegulationRepository(regulation_index)
            search_regulation = SearchRegulation(regulation_repo)

            session_service = create_session_service(resolved_sessions)
            translator = get_translator(locale)
            runtime = create_runtime(
                model=active_model,
                condominium_repository=repository,
                regulation_search=search_regulation,
                session_service=session_service,
                translator=translator,
            )
            gateway = AdkConversationGateway(runtime, repository)

            application.state.condominium_repository = repository
            application.state.list_apartment_reservations = ListApartmentReservations(repository)
            application.state.list_apartment_visitors = ListApartmentVisitors(repository)
            application.state.regulation_repository = regulation_repo
            application.state.search_regulation = search_regulation
            application.state.session_service = session_service
            application.state.runtime = runtime
            application.state.conversation_gateway = gateway
            application.state.create_session = CreateSession(repository, gateway)
            application.state.send_message = SendMessage(gateway)
            application.state.respond_confirmation = RespondConfirmation(gateway)
            application.state.get_session_events = GetSessionEvents(gateway)
            application.state.ready = True

            logger.info(
                "api.startup adk_version=%s provider=%s model=%s condominium_db=%s "
                "sessions_db=%s initial_seed=%s chapters=%d articles=%d",
                getattr(google.adk, "__version__", "unknown"),
                provider_name,
                model_name,
                resolved_condo,
                resolved_sessions,
                seeded,
                len(regulation_index.chapters),
                regulation_index.total_articles,
            )

            yield
        finally:
            application.state.ready = False
            if runtime is not None:
                try:
                    await runtime.close()
                except Exception:
                    logger.warning("api.shutdown_error resource=runtime", exc_info=True)
            if session_service is not None:
                try:
                    await session_service.close()
                except Exception:
                    logger.warning("api.shutdown_error resource=session_service", exc_info=True)
            if repository is not None:
                try:
                    repository.dispose()
                except Exception:
                    logger.warning("api.shutdown_error resource=repository", exc_info=True)

    application = FastAPI(
        title="Residencial Aurora API",
        version="0.1.0",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def request_logging_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = uuid.uuid4().hex[:8]
        request.state.request_id = request_id
        started_at = time.monotonic()
        try:
            response = await call_next(request)
        except Exception:
            session_id = request.path_params.get("session_id", "-")
            logger.exception(
                "api.internal_error request_id=%s session_id=%s",
                request_id,
                session_id,
            )
            response = JSONResponse(
                status_code=500,
                content={"detail": "Erro interno."},
            )
        duration_ms = int((time.monotonic() - started_at) * 1000)
        route = request.scope.get("route")
        route_template = getattr(route, "path", request.url.path)
        session_id = request.path_params.get("session_id", "-")
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "http.request request_id=%s route=%s %s session_id=%s status=%d duration_ms=%d",
            request_id,
            request.method,
            route_template,
            session_id,
            response.status_code,
            duration_ms,
        )
        return response

    application.include_router(router)
    return application


app = create_app()
