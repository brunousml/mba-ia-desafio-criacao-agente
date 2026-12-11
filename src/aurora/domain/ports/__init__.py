"""Internal ports (Protocols) defining infrastructure boundaries."""

from aurora.domain.ports.apartment_repository import ApartmentRepository
from aurora.domain.ports.area_repository import AreaRepository
from aurora.domain.ports.condominium_repository import CondominiumRepository
from aurora.domain.ports.condominium_schema_port import CondominiumSchemaPort
from aurora.domain.ports.conversation_gateway import ConversationGateway
from aurora.domain.ports.regulation_repository import RegulationRepository
from aurora.domain.ports.reservation_repository import ReservationRepository
from aurora.domain.ports.seed_data_source import SeedDataSource
from aurora.domain.ports.visitor_repository import VisitorRepository

__all__ = [
    "ApartmentRepository",
    "AreaRepository",
    "CondominiumRepository",
    "CondominiumSchemaPort",
    "ConversationGateway",
    "RegulationRepository",
    "ReservationRepository",
    "SeedDataSource",
    "VisitorRepository",
]
