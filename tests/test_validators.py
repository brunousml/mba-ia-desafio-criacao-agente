"""Unit tests for domain validators and AuthorizeVisitor.requires_confirmation."""

from __future__ import annotations

from typing import cast

import pytest

from aurora.application.use_cases.visitors import AuthorizeVisitor
from aurora.domain.entities import Area
from aurora.domain.ports import CondominiumRepository
from aurora.domain.validators import normalize_area, validate_iso_date, validate_visitor_name

pytestmark = pytest.mark.unit

SAMPLE_AREAS = (
    Area(id="salao-de-festas", name="Salão de Festas", fee=200.0),
    Area(id="churrasqueira", name="Churrasqueira", fee=80.0),
    Area(id="quadra-poliesportiva", name="Quadra Poliesportiva", fee=0.0),
)


def test_normalize_area_matches_ids_names_and_unambiguous_prefixes() -> None:
    assert normalize_area("salao-de-festas", SAMPLE_AREAS) == SAMPLE_AREAS[0]
    assert normalize_area("  Salão de Festas  ", SAMPLE_AREAS) == SAMPLE_AREAS[0]
    assert normalize_area("salao_de_festas", SAMPLE_AREAS) == SAMPLE_AREAS[0]
    assert normalize_area("salao", SAMPLE_AREAS) == SAMPLE_AREAS[0]
    assert normalize_area("quadra", SAMPLE_AREAS) == SAMPLE_AREAS[2]
    assert normalize_area("piscina", SAMPLE_AREAS) is None
    assert normalize_area("   ", SAMPLE_AREAS) is None


def test_validate_iso_date_accepts_only_valid_calendar_dates() -> None:
    assert validate_iso_date("2030-05-15") == "2030-05-15"
    assert validate_iso_date(" 2030-05-15 ") == "2030-05-15"
    assert validate_iso_date("15/05/2030") is None
    assert validate_iso_date("2030-5-15") is None
    assert validate_iso_date("2030-02-30") is None


def test_validate_visitor_name_normalizes_whitespace_and_rejects_blank() -> None:
    assert validate_visitor_name("  Maria   Silva  ") == "Maria Silva"
    assert validate_visitor_name("   ") is None
    assert validate_visitor_name("") is None


def test_authorize_visitor_requires_confirmation_only_for_valid_inputs() -> None:
    uc = AuthorizeVisitor(cast(CondominiumRepository, object()))
    assert uc.requires_confirmation("Maria Silva", "2030-05-15") is True
    assert uc.requires_confirmation("   ", "2030-05-15") is False
    assert uc.requires_confirmation("Maria Silva", "15/05/2030") is False
    assert uc.requires_confirmation("", "invalid") is False
