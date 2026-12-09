"""Static and unit tests for Wave 2 tool contracts and validation (C-04, C-05, U-05)."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from aurora.application.use_cases.regulation import SearchRegulation
from aurora.application.use_cases.validation import (
    normalize_area,
    validate_iso_date,
    validate_visitor_name,
)
from aurora.domain.entities import Area
from aurora.infrastructure.adk.tools import (
    build_regulation_tools,
    build_reservation_tools,
    build_visitor_tools,
)
from aurora.infrastructure.persistence.repository import SqlAlchemyCondominiumRepository
from aurora.infrastructure.regulation.bm25_search import Bm25RegulationRepository
from aurora.infrastructure.regulation.markdown_parser import load_regulation_index

PROHIBITED_PARAM_NAMES = frozenset(
    {
        "apartamento",
        "apto",
        "unidade",
        "numero",
        "apartment",
        "apt",
        "unit",
        "unit_number",
    }
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = PROJECT_ROOT / "src" / "aurora" / "infrastructure" / "adk" / "tools"
AGENTS_DIR = PROJECT_ROOT / "src" / "aurora" / "infrastructure" / "adk" / "agents"


@pytest.mark.estatico
def test_c04_no_tool_accepts_apartment_parameter(tmp_path: Path) -> None:
    """C-04: No registered tool may accept an apartment/unit parameter."""
    repo = SqlAlchemyCondominiumRepository(tmp_path / "unused.db")
    reg_repo = Bm25RegulationRepository(
        load_regulation_index(PROJECT_ROOT / "dados" / "regulamento.md")
    )
    all_tools = (
        *build_reservation_tools(repo).all_tools,
        *build_visitor_tools(repo).all_tools,
        *build_regulation_tools(SearchRegulation(reg_repo)).all_tools,
    )

    assert len(all_tools) == 8
    for tool in all_tools:
        sig = inspect.signature(tool.func)
        param_names = {name.lower() for name in sig.parameters}
        forbidden_found = param_names & PROHIBITED_PARAM_NAMES
        assert not forbidden_found, (
            f"Tool '{tool.name}' exposes forbidden parameter(s): {forbidden_found}"
        )


@pytest.mark.estatico
def test_c05_tools_never_write_apartment_state_and_no_output_key() -> None:
    """C-05: Tools never mutate state['apartamento'] and agents never set output_key."""
    for py_file in sorted(TOOLS_DIR.glob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Subscript):
                        segment = ast.get_source_segment(source, target)
                        assert segment is None or "state" not in segment, (
                            f"Direct state mutation found in {py_file.name}: {segment}"
                        )
            if isinstance(node, ast.Delete):
                for target in node.targets:
                    segment = ast.get_source_segment(source, target)
                    assert segment is None or "state" not in segment, (
                        f"Direct state deletion found in {py_file.name}: {segment}"
                    )
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"setdefault", "update", "pop", "clear", "popitem"}
            ):
                owner = ast.get_source_segment(source, node.func.value)
                assert owner is None or "state" not in owner, (
                    f"State mutation call found in {py_file.name}: {owner}.{node.func.attr}"
                )

    if AGENTS_DIR.is_dir():
        for py_file in sorted(AGENTS_DIR.glob("*.py")):
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.keyword) and node.arg == "output_key":
                    pytest.fail(f"Forbidden output_key found in {py_file.name}")


@pytest.mark.unit
def test_u05_normalize_area_and_validate_iso_date() -> None:
    """U-05: normalize_area handles accents/case/ids; invalid area/date return None."""
    areas = (
        Area(id="salao-de-festas", name="Salão de festas", fee=150.0),
        Area(id="churrasqueira", name="Churrasqueira", fee=80.0),
        Area(id="quadra", name="Quadra poliesportiva", fee=0.0),
    )

    for raw in ("Salão de Festas", "salao de festas", "salao-de-festas", "SALÃO", "salao"):
        resolved = normalize_area(raw, areas)
        assert resolved is not None
        assert resolved.id == "salao-de-festas"

    assert normalize_area("Churrasqueira", areas) == areas[1]
    assert normalize_area("quadra", areas) == areas[2]
    assert normalize_area("Quadra poliesportiva", areas) == areas[2]

    assert normalize_area("piscina", areas) is None
    assert normalize_area("s", areas) is None
    assert normalize_area("c", areas) is None
    assert normalize_area("q", areas) is None
    assert normalize_area("", areas) is None
    assert normalize_area("   ", areas) is None

    assert validate_iso_date("2030-04-20") == "2030-04-20"
    assert validate_iso_date(" 2030-05-11 ") == "2030-05-11"
    assert validate_iso_date("20/04/2030") is None
    assert validate_iso_date("2030-4-20") is None
    assert validate_iso_date("2030-02-30") is None
    assert validate_iso_date("amanha") is None

    assert validate_visitor_name("  Joana   Ribeiro ") == "Joana Ribeiro"
    assert validate_visitor_name("   ") is None
