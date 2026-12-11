"""Fail-closed decorator converting session and transient lock errors into localized dicts."""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable
from typing import Any, overload

from aurora.domain.exceptions.database_lock_timeout_error import DatabaseLockTimeoutError
from aurora.domain.exceptions.session_missing_apartment_error import SessionMissingApartmentError
from aurora.infrastructure.adk.tools.constants import ToolStatus
from aurora.infrastructure.adk.tools.session_context import session_id_of
from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.translator import Translator, get_translator

logger = logging.getLogger(__name__)


class _SafeToolDecorator:
    def __init__(self, translator: Translator) -> None:
        self._translator = translator

    def __call__[**P](self, target: Callable[P, dict[str, Any]]) -> Callable[P, dict[str, Any]]:
        translator = self._translator

        @functools.wraps(target)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> dict[str, Any]:
            try:
                return target(*args, **kwargs)
            except SessionMissingApartmentError:
                logger.error(
                    "tool.session_without_apartment tool=%s session_id=%s",
                    target.__name__,
                    session_id_of(kwargs.get("tool_context")),
                )
                return {
                    "status": ToolStatus.ERROR,
                    "message": translator.translate(MessageKey.TOOL_SESSION_INVALID),
                }
            except DatabaseLockTimeoutError:
                logger.warning("tool.temporary_error tool=%s", target.__name__)
                return {
                    "status": ToolStatus.TEMPORARY_ERROR,
                    "message": translator.translate(MessageKey.TOOL_TEMPORARY_ERROR),
                }

        return wrapper


@overload
def safe_tool[**P](
    func: Callable[P, dict[str, Any]],
    *,
    translator: Translator | None = None,
) -> Callable[P, dict[str, Any]]: ...


@overload
def safe_tool(
    func: None = None,
    *,
    translator: Translator | None = None,
) -> _SafeToolDecorator: ...


def safe_tool[**P](
    func: Callable[P, dict[str, Any]] | None = None,
    *,
    translator: Translator | None = None,
) -> Callable[P, dict[str, Any]] | _SafeToolDecorator:
    """Convert fail-closed session and transient lock errors into localized tool dicts.

    Preserves the wrapped function signature via functools.wraps so Google ADK
    builds the exact tool declaration without exposing internal parameters.
    """
    decorator = _SafeToolDecorator(translator or get_translator())
    if func is not None:
        return decorator(func)
    return decorator
