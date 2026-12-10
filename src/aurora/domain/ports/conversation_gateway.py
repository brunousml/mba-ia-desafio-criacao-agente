"""Conversation runtime gateway port isolating application use cases from ADK."""

from __future__ import annotations

from typing import Any, Protocol

from aurora.domain.entities.conversation_turn import ConversationTurn


class ConversationGateway(Protocol):
    """Async boundary for session lifecycle, messaging, confirmations, and events."""

    async def create_session(self, apartment: str) -> str:
        """Create a new persistent session bound to an apartment and return its session_id."""
        ...

    async def send_message(self, session_id: str, text: str) -> ConversationTurn:
        """Send a text message to a session and return the reply and pending confirmations."""
        ...

    async def respond_confirmation(
        self,
        session_id: str,
        confirmation_id: str,
        confirmed: bool,
    ) -> ConversationTurn:
        """Answer a pending confirmation in a session and resume agent execution."""
        ...

    async def get_events(self, session_id: str) -> list[dict[str, Any]]:
        """Return all persisted session events in recording order as JSON-safe dicts."""
        ...
