"""Session apartment isolation helper and fail-closed decorator (G2)."""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable
from typing import Any

from google.adk.tools import ToolContext

from aurora.domain.exceptions import (
    DatabaseLockTimeoutError,
    SessionMissingApartmentError,
)
from aurora.infrastructure.adk.tools.messages import (
    INVALID_SESSION_MSG,
    TEMPORARY_ERROR_MSG,
)

logger = logging.getLogger(__name__)

APARTMENT_STATE_KEY = "apartamento"


def get_session_apartment(tool_context: ToolContext) -> str:
    """Read the immutable apartment bound to the current session state (G2-02, G2-03)."""
    apartment = tool_context.state.get(APARTMENT_STATE_KEY)
    if not isinstance(apartment, str) or not apartment.strip():
        raise SessionMissingApartmentError("Session state does not contain an apartment.")
    return apartment.strip()


def session_id_of(tool_context: object) -> str:
    """Best-effort session id for log correlation."""
    session = getattr(tool_context, "session", None)
    return str(getattr(session, "id", "-"))


def log_tool(tool: str, status: str, tool_context: object, apartment: str) -> None:
    """Emit the `tool.executada` line (never free-text arguments or listing results)."""
    logger.info(
        "tool.executada tool=%s status=%s session_id=%s apartamento=%s",
        tool,
        status,
        session_id_of(tool_context),
        apartment,
    )


def safe_tool[**P](func: Callable[P, dict[str, Any]]) -> Callable[P, dict[str, Any]]:
    """Convert fail-closed session and transient lock errors into tool dicts.

    Preserves the wrapped function signature via functools.wraps so Google ADK
    builds the exact tool declaration without exposing internal parameters.
    """

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> dict[str, Any]:
        try:
            return func(*args, **kwargs)
        except SessionMissingApartmentError:
            logger.error(
                "tool.sessao_sem_apartamento tool=%s session_id=%s",
                func.__name__,
                session_id_of(kwargs.get("tool_context")),
            )
            return {"status": "erro", "mensagem": INVALID_SESSION_MSG}
        except DatabaseLockTimeoutError:
            logger.warning("tool.erro_temporario tool=%s", func.__name__)
            return {"status": "erro_temporario", "mensagem": TEMPORARY_ERROR_MSG}

    return wrapper
