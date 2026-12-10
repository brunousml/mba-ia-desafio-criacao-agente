"""Use case: approve or reject a pending action confirmation in a session."""

from __future__ import annotations

from aurora.domain.entities import ConversationTurn
from aurora.domain.ports import ConversationGateway


class RespondConfirmation:
    """Resume a paused tool confirmation with explicit approval or rejection (G1)."""

    def __init__(self, gateway: ConversationGateway) -> None:
        self._gateway = gateway

    async def execute(
        self,
        session_id: str,
        confirmation_id: str,
        confirmed: bool,
    ) -> ConversationTurn:
        """Answer a pending confirmation and return the resumed turn output."""
        return await self._gateway.respond_confirmation(session_id, confirmation_id, confirmed)
