"""Immutable domain entities and value objects for Residencial Aurora."""

from aurora.domain.entities.apartment import Apartment
from aurora.domain.entities.area import Area
from aurora.domain.entities.article import Article
from aurora.domain.entities.chapter import Chapter
from aurora.domain.entities.conversation_turn import ConversationTurn
from aurora.domain.entities.pending_confirmation import PendingConfirmation
from aurora.domain.entities.regulation_index import RegulationIndex
from aurora.domain.entities.regulation_search_result import RegulationSearchResult
from aurora.domain.entities.reservation import Reservation
from aurora.domain.entities.reservation_status import ReservationStatus
from aurora.domain.entities.seed_snapshot import SeedSnapshot
from aurora.domain.entities.unavailable import Unavailable
from aurora.domain.entities.visitor import Visitor

__all__ = [
    "Apartment",
    "Area",
    "Article",
    "Chapter",
    "ConversationTurn",
    "PendingConfirmation",
    "RegulationIndex",
    "RegulationSearchResult",
    "Reservation",
    "ReservationStatus",
    "SeedSnapshot",
    "Unavailable",
    "Visitor",
]
