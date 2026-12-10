"""ADK-backed ConversationGateway with per-session locking and error translation."""

from __future__ import annotations

import asyncio
import logging
import sys
import time
from typing import Any
from weakref import WeakValueDictionary

import httpx
from google.adk.events import Event
from google.genai import errors as genai_errors
from google.genai import types

from aurora.domain.entities import ConversationTurn, PendingConfirmation
from aurora.domain.exceptions import (
    ConfirmationNotPendingError,
    ConfirmationRejectionReason,
    ModelUnavailableError,
    SessionNotFoundError,
)
from aurora.domain.ports import CondominiumRepository
from aurora.infrastructure.adk.runtime import AuroraRuntime
from aurora.interfaces.http.confirmations import (
    ADK_CONFIRMATION_TOOL_NAME,
    build_confirmation_response,
    extract_confirmation_state,
    pending_confirmations,
    verify_resumption,
)

logger = logging.getLogger(__name__)

RESIDENT_USER_ID = "resident"


def _is_model_unavailable_error(exc: BaseException) -> bool:
    """Return True for transient LLM/provider transport errors that map to HTTP 503."""
    if isinstance(
        exc,
        (
            genai_errors.APIError,
            httpx.TimeoutException,
            httpx.ConnectError,
            TimeoutError,
        ),
    ):
        return True
    litellm_mod = sys.modules.get("litellm")
    if litellm_mod is not None:
        litellm_exc = getattr(getattr(litellm_mod, "exceptions", None), "APIError", None)
        if isinstance(litellm_exc, type) and isinstance(exc, litellm_exc):
            return True
    return False


def _extract_error_status_code(exc: BaseException) -> str:
    code = getattr(exc, "code", None)
    if code is None:
        code = getattr(exc, "status_code", None)
    return str(code) if code is not None else "-"


def _extract_reply_text(events: list[Event]) -> str:
    """Collect non-thought text parts from final agent response events."""
    texts: list[str] = []
    for event in events:
        if not event.is_final_response():
            continue
        if event.author == "user" or event.content is None or not event.content.parts:
            continue
        for part in event.content.parts:
            if part.text and not part.thought:
                texts.append(part.text)
    return "\n".join(texts)


def _count_model_calls(events: list[Event]) -> int:
    """Count model-authored turns in a list of newly produced ADK events."""
    return sum(
        1
        for event in events
        if event.content is not None and event.content.role == "model" and event.author != "user"
    )


class AdkConversationGateway:
    """Concrete ConversationGateway bridging FastAPI to ADK Runner and DatabaseSessionService."""

    def __init__(
        self,
        runtime: AuroraRuntime,
        condominium_repository: CondominiumRepository,
    ) -> None:
        self._runtime = runtime
        self._repository = condominium_repository
        self._locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    def _session_lock(self, session_id: str) -> asyncio.Lock:
        lock = self._locks.get(session_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[session_id] = lock
        return lock

    async def create_session(self, apartment: str) -> str:
        """Create a persisted ADK session with immutable apartment state (G2)."""
        session = await self._runtime.session_service.create_session(
            app_name=self._runtime.app.name,
            user_id=RESIDENT_USER_ID,
            state={"apartment": apartment},
        )
        return session.id

    async def send_message(self, session_id: str, text: str) -> ConversationTurn:
        """Serialize execution per session, run the ADK Runner, and recompute pendings."""
        async with self._session_lock(session_id):
            session = await self._runtime.session_service.get_session(
                app_name=self._runtime.app.name,
                user_id=RESIDENT_USER_ID,
                session_id=session_id,
            )
            if session is None:
                raise SessionNotFoundError(f"Session '{session_id}' not found.")

            user_message = types.Content(role="user", parts=[types.Part(text=text)])
            new_events = await self._run_turn(session_id, user_message)

            reloaded = await self._runtime.session_service.get_session(
                app_name=self._runtime.app.name,
                user_id=RESIDENT_USER_ID,
                session_id=session_id,
            )
            areas = self._repository.list_areas()
            pendings = (
                pending_confirmations(reloaded.events, areas, session_id=session_id)
                if reloaded is not None
                else []
            )
            self._log_new_pending_confirmations(session_id, new_events, pendings)
            return ConversationTurn(
                reply=_extract_reply_text(new_events),
                pending_confirmations=tuple(pendings),
            )

    async def respond_confirmation(
        self,
        session_id: str,
        confirmation_id: str,
        confirmed: bool,
    ) -> ConversationTurn:
        """Validate pending confirmation under session lock, resume ADK, and verify execution."""
        started_at = time.monotonic()
        async with self._session_lock(session_id):
            session = await self._runtime.session_service.get_session(
                app_name=self._runtime.app.name,
                user_id=RESIDENT_USER_ID,
                session_id=session_id,
            )
            if session is None:
                raise SessionNotFoundError(f"Session '{session_id}' not found.")

            areas = self._repository.list_areas()
            current_pendings, answered_ids = extract_confirmation_state(
                session.events,
                areas,
                session_id=session_id,
            )
            target = next((item for item in current_pendings if item.id == confirmation_id), None)
            if target is None:
                reason: ConfirmationRejectionReason = (
                    "already_answered" if confirmation_id in answered_ids else "unknown"
                )
                logger.info(
                    "confirmation.rejected session_id=%s confirmation_id=%s reason=%s",
                    session_id,
                    confirmation_id,
                    reason,
                )
                raise ConfirmationNotPendingError(
                    "No pending confirmation with this id in this session.",
                    reason=reason,
                )

            response_message = build_confirmation_response(confirmation_id, confirmed)
            new_events = await self._run_turn(session_id, response_message)

            if confirmed:
                verify_resumption(new_events, target, session_id=session_id)

            reloaded = await self._runtime.session_service.get_session(
                app_name=self._runtime.app.name,
                user_id=RESIDENT_USER_ID,
                session_id=session_id,
            )
            updated_pendings = (
                pending_confirmations(reloaded.events, areas, session_id=session_id)
                if reloaded is not None
                else []
            )
            duration_ms = int((time.monotonic() - started_at) * 1000)
            logger.info(
                "confirmation.answered session_id=%s confirmation_id=%s action=%s "
                "confirmed=%s duration_ms=%d",
                session_id,
                confirmation_id,
                target.action,
                confirmed,
                duration_ms,
            )
            return ConversationTurn(
                reply=_extract_reply_text(new_events),
                pending_confirmations=tuple(updated_pendings),
            )

    async def get_events(self, session_id: str) -> list[dict[str, Any]]:
        """Return all persisted events for a session serialized as JSON-safe dicts."""
        session = await self._runtime.session_service.get_session(
            app_name=self._runtime.app.name,
            user_id=RESIDENT_USER_ID,
            session_id=session_id,
        )
        if session is None:
            raise SessionNotFoundError(f"Session '{session_id}' not found.")
        return [
            event.model_dump(mode="json", exclude_none=True, by_alias=True)
            for event in session.events
        ]

    async def _run_turn(self, session_id: str, new_message: types.Content) -> list[Event]:
        started_at = time.monotonic()
        new_events: list[Event] = []
        try:
            async for event in self._runtime.runner.run_async(
                user_id=RESIDENT_USER_ID,
                session_id=session_id,
                new_message=new_message,
            ):
                new_events.append(event)
        except Exception as exc:
            if not _is_model_unavailable_error(exc):
                raise
            logger.warning(
                "model.unavailable session_id=%s error=%s status_code=%s",
                session_id,
                type(exc).__name__,
                _extract_error_status_code(exc),
            )
            raise ModelUnavailableError("Model is temporarily unavailable.") from exc

        duration_ms = int((time.monotonic() - started_at) * 1000)
        invocation_id = new_events[-1].invocation_id if new_events else "-"
        logger.info(
            "runner.execution session_id=%s invocation_id=%s new_events=%d "
            "model_calls=%d duration_ms=%d",
            session_id,
            invocation_id,
            len(new_events),
            _count_model_calls(new_events),
            duration_ms,
        )
        return new_events

    def _log_new_pending_confirmations(
        self,
        session_id: str,
        new_events: list[Event],
        pendings: list[PendingConfirmation],
    ) -> None:
        new_ids = {
            fc.id
            for ev in new_events
            for fc in ev.get_function_calls()
            if fc.name == ADK_CONFIRMATION_TOOL_NAME and fc.id
        }
        for pending in pendings:
            if pending.id not in new_ids:
                continue
            if pending.action == "reservar_area":
                logger.info(
                    "confirmation.requested session_id=%s confirmation_id=%s action=%s "
                    "area=%s date=%s",
                    session_id,
                    pending.id,
                    pending.action,
                    pending.details.get("area", "-"),
                    pending.details.get("data", "-"),
                )
            else:
                # Never log visitor name (privacy requirement in FDD 03 §8).
                logger.info(
                    "confirmation.requested session_id=%s confirmation_id=%s action=%s date=%s",
                    session_id,
                    pending.id,
                    pending.action,
                    pending.details.get("data", "-"),
                )
