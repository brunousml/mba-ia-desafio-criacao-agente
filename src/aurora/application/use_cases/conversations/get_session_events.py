"""Use case: retrieve all persisted events of a conversation session."""

from __future__ import annotations

from typing import Any

from aurora.domain.ports import ConversationGateway


class GetSessionEvents:
    """Read all persisted session events in recording order."""

    def __init__(self, gateway: ConversationGateway) -> None:
        self._gateway = gateway

    async def execute(self, session_id: str) -> list[dict[str, Any]]:
        """Return serialized events for the given session_id."""
        return await self._gateway.get_events(session_id)
