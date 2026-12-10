"""FastAPI application factory and lifespan composition root."""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from aurora.application.use_cases.regulation import SearchRegulation
from aurora.application.use_cases.restore_data import InitializeCondominiumData
from aurora.application.use_cases.verification import (
    ListApartmentReservations,
    ListApartmentVisitors,
)
from aurora.infrastructure.adk.session_service import create_session_service
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.persistence.seed_loader import (
    JsonSeedDataSource,
    resolve_data_dir,
)
from aurora.infrastructure.regulation.bm25_search import Bm25RegulationRepository
from aurora.infrastructure.regulation.markdown_parser import load_regulation_index
from aurora.interfaces.http.routes import router

logger = logging.getLogger(__name__)


def _resolve_db_paths(
    condominium_db: Path | None,
    sessions_db: Path | None,
) -> tuple[Path, Path]:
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
) -> FastAPI:
    """Create and wire the Residencial Aurora FastAPI application."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.ready = False
        repository: SqlAlchemyCondominiumRepository | None = None
        session_service = None
        try:
            resolved_condo, resolved_sessions = _resolve_db_paths(condominium_db, sessions_db)
            resolved_data = resolve_data_dir(data_dir)

            repository = SqlAlchemyCondominiumRepository(resolved_condo)
            seed_source = JsonSeedDataSource(resolved_data)
            seeded = InitializeCondominiumData(repository, seed_source).execute()
            logger.info(
                "Condominium database ready at %s (initial_seed=%s)",
                resolved_condo,
                seeded,
            )

            regulation_index = load_regulation_index(resolved_data / "regulamento.md")
            regulation_repo = Bm25RegulationRepository(regulation_index)
            session_service = create_session_service(resolved_sessions)
            logger.info(
                "Loaded regulation (%d chapters, %d articles) and session store at %s",
                len(regulation_index.chapters),
                regulation_index.total_articles,
                resolved_sessions,
            )

            application.state.condominium_repository = repository
            application.state.list_apartment_reservations = ListApartmentReservations(repository)
            application.state.list_apartment_visitors = ListApartmentVisitors(repository)
            application.state.regulation_repository = regulation_repo
            application.state.search_regulation = SearchRegulation(regulation_repo)
            application.state.session_service = session_service
            application.state.ready = True

            yield
        finally:
            application.state.ready = False
            if session_service is not None:
                await session_service.close()
            if repository is not None:
                repository.dispose()

    application = FastAPI(
        title="Residencial Aurora API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.include_router(router)
    return application


app = create_app()
