"""Session apartment isolation helper and session id extraction (G2)."""

from __future__ import annotations

from google.adk.tools import ToolContext

from aurora.domain.exceptions.session_missing_apartment_error import SessionMissingApartmentError

APARTMENT_STATE_KEY = "apartment"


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
