"""Internal ports (Protocols) defining infrastructure boundaries."""

from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.domain.ports.conversation_gateway import ConversationGateway
from aurora.domain.ports.regulation_repository import RegulationRepository
from aurora.domain.ports.seed_data_source import SeedDataSource

__all__ = [
    "CondominiumRepository",
    "ConversationGateway",
    "RegulationRepository",
    "SeedDataSource",
]
