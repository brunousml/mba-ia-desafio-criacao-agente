"""Use case: create a conversation session bound to an existing apartment."""

from __future__ import annotations

from aurora.domain.exceptions import ApartmentNotFoundError
from aurora.domain.ports import CondominiumRepository, ConversationGateway


class CreateSession:
    """Validate apartment existence and open a persistent session bound to it (G2)."""

    def __init__(
        self,
        repository: CondominiumRepository,
        gateway: ConversationGateway,
    ) -> None:
        self._repository = repository
        self._gateway = gateway

    async def execute(self, apartment: str) -> str:
        """Return a new session_id or raise ApartmentNotFoundError."""
        normalized = apartment.strip()
        if not normalized or self._repository.get_apartment(normalized) is None:
            raise ApartmentNotFoundError(f"Apartment '{apartment}' does not exist.")
        return await self._gateway.create_session(normalized)
