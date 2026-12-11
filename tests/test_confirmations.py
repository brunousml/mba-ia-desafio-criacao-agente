"""Static and unit tests for Wave 4 confirmations and session isolation (C-05, C-10, U-06, U-07)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from google.adk.events import Event
from google.genai import types

from aurora.domain.entities import Area, PendingConfirmation
from aurora.infrastructure.adk.confirmations import (
    ADK_CONFIRMATION_TOOL_NAME,
    build_confirmation_response,
    pending_confirmations,
    translate_confirmation,
    verify_resumption,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src" / "aurora"
FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures" / "events"

AREAS = (
    Area(id="salao-de-festas", name="Salão de festas", fee=150.0),
    Area(id="churrasqueira", name="Churrasqueira", fee=80.0),
    Area(id="quadra", name="Quadra poliesportiva", fee=0.0),
)


def _load_fixture_events(filename: str) -> list[Event]:
    raw = json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))
    return [Event.model_validate(item) for item in raw]


@pytest.mark.static
def test_c05_apartment_state_written_only_on_session_creation() -> None:
    """C-05: state['apartment'] is only written in create_session (conversation_gateway.py)."""
    allowed_file = SRC_DIR / "infrastructure" / "adk" / "conversation_gateway.py"
    for py_file in sorted(SRC_DIR.rglob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
        parent_map: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parent_map[child] = parent

        def _enclosing_function(node: ast.AST, parents: dict[ast.AST, ast.AST] = parent_map) -> str:
            curr: ast.AST | None = node
            while curr is not None:
                if isinstance(curr, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return curr.name
                curr = parents.get(curr)
            return "<module>"

        def _dict_has_apartment_key(dict_node: ast.Dict) -> bool:
            return any(
                isinstance(k, ast.Constant) and k.value == "apartment" for k in dict_node.keys
            )

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if (
                        kw.arg == "state"
                        and isinstance(kw.value, ast.Dict)
                        and _dict_has_apartment_key(kw.value)
                    ):
                        enclosing = _enclosing_function(node)
                        assert py_file == allowed_file and enclosing == "create_session", (
                            f"state['apartment'] written outside create_session: "
                            f"{py_file}:{enclosing}"
                        )
                if isinstance(node.func, ast.Attribute) and node.func.attr in {
                    "update",
                    "setdefault",
                }:
                    if (
                        node.func.attr == "setdefault"
                        and node.args
                        and isinstance(node.args[0], ast.Constant)
                        and node.args[0].value == "apartment"
                    ):
                        pytest.fail(f"state.setdefault('apartment', ...) found in {py_file}")
                    if (
                        node.func.attr == "update"
                        and node.args
                        and isinstance(node.args[0], ast.Dict)
                        and _dict_has_apartment_key(node.args[0])
                    ):
                        pytest.fail(f"state.update({{'apartment': ...}}) found in {py_file}")
                    if node.func.attr == "update" and any(
                        kw.arg == "apartment" for kw in node.keywords
                    ):
                        pytest.fail(f"state.update(apartment=...) found in {py_file}")
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if (
                        isinstance(target, ast.Subscript)
                        and isinstance(target.slice, ast.Constant)
                        and target.slice.value == "apartment"
                    ):
                        pytest.fail(f"Direct state['apartment'] assignment found in {py_file}")


@pytest.mark.static
def test_c10_adk_request_confirmation_written_only_in_build_confirmation_response() -> None:
    """C-10: FunctionResponse for adk_request_confirmation is only built in response_builder.py."""
    confirmations_file = (
        SRC_DIR / "infrastructure" / "adk" / "confirmations" / "response_builder.py"
    )
    matches: list[tuple[Path, str]] = []

    def _is_confirmation_name_expr(expr: ast.expr) -> bool:
        if isinstance(expr, ast.Constant) and expr.value == ADK_CONFIRMATION_TOOL_NAME:
            return True
        return isinstance(expr, ast.Name) and expr.id == "ADK_CONFIRMATION_TOOL_NAME"

    for py_file in sorted(SRC_DIR.rglob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
        parent_map: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parent_map[child] = parent

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func_name = (
                node.func.attr
                if isinstance(node.func, ast.Attribute)
                else node.func.id
                if isinstance(node.func, ast.Name)
                else ""
            )
            if func_name != "FunctionResponse":
                continue
            has_confirmation_name = any(
                kw.arg == "name" and _is_confirmation_name_expr(kw.value) for kw in node.keywords
            ) or any(_is_confirmation_name_expr(arg) for arg in node.args)
            if not has_confirmation_name:
                continue

            enclosing = "<module>"
            curr: ast.AST | None = node
            while curr is not None:
                if isinstance(curr, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    enclosing = curr.name
                    break
                curr = parent_map.get(curr)
            matches.append((py_file, enclosing))

    assert matches == [(confirmations_file, "build_confirmation_response")], (
        f"Unexpected FunctionResponse(name='adk_request_confirmation') writers: {matches}"
    )


@pytest.mark.unit
def test_u06_pending_confirmations_on_real_event_fixtures() -> None:
    """U-06: pending_confirmations returns 1 before response, 0 after approved/denied or empty."""
    assert pending_confirmations([], AREAS) == []

    s1_events = _load_fixture_events("s1_approved.json")
    # Slice up to and including the adk_request_confirmation FunctionCall event (before response).
    req_idx = next(
        idx
        for idx, ev in enumerate(s1_events)
        if any(fc.name == ADK_CONFIRMATION_TOOL_NAME for fc in ev.get_function_calls())
    )
    before_approval = pending_confirmations(s1_events[: req_idx + 1], AREAS)
    assert len(before_approval) == 1
    assert before_approval[0].action == "reservar_area"
    assert before_approval[0].details == {
        "area": "salao-de-festas",
        "data": "2030-04-20",
        "taxa": 150.0,
    }

    # Full S-1 (after approval) and S-2 (after denial) must have 0 pending confirmations.
    assert pending_confirmations(s1_events, AREAS) == []
    s2_events = _load_fixture_events("s2_denied.json")
    assert pending_confirmations(s2_events, AREAS) == []


@pytest.mark.unit
def test_u07_translate_confirmation_reservation_visitor_and_unknown(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """U-07: translate_confirmation maps reservation, visitor, and unknown actions safely."""
    res_fc = types.FunctionCall(
        id="conf-res-1",
        name=ADK_CONFIRMATION_TOOL_NAME,
        args={
            "originalFunctionCall": {
                "name": "reserve_area",
                "args": {"area": "Salão de Festas", "date": "2030-04-20"},
            },
            "toolConfirmation": {"hint": "confirm", "confirmed": False},
        },
    )
    res_pending = translate_confirmation(res_fc, AREAS, invocation_id="inv-1")
    assert res_pending == PendingConfirmation(
        id="conf-res-1",
        action="reservar_area",
        details={"area": "salao-de-festas", "data": "2030-04-20", "taxa": 150.0},
        invocation_id="inv-1",
    )

    vis_fc = types.FunctionCall(
        id="conf-vis-1",
        name=ADK_CONFIRMATION_TOOL_NAME,
        args={
            "originalFunctionCall": {
                "name": "authorize_visitor",
                "args": {"name": "Joana Ribeiro", "date": "2030-04-21"},
            }
        },
    )
    vis_pending = translate_confirmation(vis_fc, AREAS, invocation_id="inv-2")
    assert vis_pending == PendingConfirmation(
        id="conf-vis-1",
        action="autorizar_visitante",
        details={"nome": "Joana Ribeiro", "data": "2030-04-21"},
        invocation_id="inv-2",
    )

    unknown_fc = types.FunctionCall(
        id="conf-unk-1",
        name=ADK_CONFIRMATION_TOOL_NAME,
        args={"originalFunctionCall": {"name": "some_other_tool", "args": {}}},
    )
    with caplog.at_level("ERROR"):
        unk_pending = translate_confirmation(unknown_fc, AREAS, session_id="s-1")
    assert unk_pending.action == "some_other_tool"
    assert unk_pending.details == {}
    assert "confirmation.unknown_action" in caplog.text


@pytest.mark.unit
def test_build_confirmation_response_and_verify_resumption(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """build_confirmation_response builds exact FunctionResponse; verify_resumption detects gaps."""
    content = build_confirmation_response("conf-123", True)
    assert content.role == "user"
    assert content.parts is not None and len(content.parts) == 1
    fr = content.parts[0].function_response
    assert fr is not None
    assert fr.id == "conf-123"
    assert fr.name == ADK_CONFIRMATION_TOOL_NAME
    assert fr.response == {"confirmed": True}

    s1_events = _load_fixture_events("s1_approved.json")
    pending = PendingConfirmation(
        id="adk-1f6a10cc-5d4a-4688-bcf4-a4bb35d55706",
        action="reservar_area",
        details={"area": "salao-de-festas", "data": "2030-04-20", "taxa": 150.0},
        invocation_id="inv-1",
    )
    assert verify_resumption(s1_events, pending, session_id="s-1") is True

    with caplog.at_level("ERROR"):
        assert verify_resumption([], pending, session_id="s-1") is False
    assert "confirmation.resumption_without_execution" in caplog.text
