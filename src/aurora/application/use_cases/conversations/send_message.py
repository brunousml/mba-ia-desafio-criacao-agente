"""Use case: send a resident message in an existing conversation session."""

from __future__ import annotations

from aurora.domain.entities import ConversationTurn
from aurora.domain.ports import ConversationGateway


class SendMessage:
    """Dispatch a resident text message and return the reply plus pending confirmations."""

    def __init__(self, gateway: ConversationGateway) -> None:
        self._gateway = gateway

    async def execute(self, session_id: str, text: str) -> ConversationTurn:
        """Run a conversation turn for a text message."""
        return await self._gateway.send_message(session_id, text)
