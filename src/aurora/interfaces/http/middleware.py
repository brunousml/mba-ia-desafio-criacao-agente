"""HTTP middleware for request tracing, structured logging, and unhandled error guarding."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


async def request_logging_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Attach a request ID, log latency/status, and convert unexpected errors to HTTP 500."""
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
