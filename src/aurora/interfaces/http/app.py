"""FastAPI application factory and HTTP composition root."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI

from aurora.infrastructure.config import Config
from aurora.interfaces.http.exception_handlers import register_exception_handlers
from aurora.interfaces.http.lifespan import build_lifespan
from aurora.interfaces.http.middleware import request_logging_middleware
from aurora.interfaces.http.routes import router


def create_app(
    *,
    condominium_db: Path | None = None,
    sessions_db: Path | None = None,
    data_dir: Path | None = None,
    model: Any | None = None,
    config: Config | None = None,
) -> FastAPI:
    """Create and wire the Residencial Aurora FastAPI application."""
    application = FastAPI(
        title="Residencial Aurora API",
        version="0.1.0",
        lifespan=build_lifespan(
            condominium_db=condominium_db,
            sessions_db=sessions_db,
            data_dir=data_dir,
            model=model,
            config=config,
        ),
    )
    register_exception_handlers(application)
    application.middleware("http")(request_logging_middleware)
    application.include_router(router)
    return application


app = create_app()
