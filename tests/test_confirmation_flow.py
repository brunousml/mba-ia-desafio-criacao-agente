"""Wave 2 tools driven by a real ADK Runner, plus the recorded event fixtures."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from confirmation_flow import (
    CONFIRMATION_CALL,
    FIXTURES_DIR,
    RESERVATION,
    VISITOR,
    Action,
    run_confirmation_flow,
)


def _shape(events: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    """Reduce events to (author, part kind, tool name), ignoring ids and timestamps."""
    shape = []
    for event in events:
        for part in event.get("content", {}).get("parts", []):
            for kind in ("functionCall", "functionResponse"):
                if kind in part:
                    shape.append((event["author"], kind, part[kind]["name"]))
            if "text" in part:
                shape.append((event["author"], "text", ""))
    return shape


def _outcome(events: list[dict[str, Any]], tool: str) -> str:
    """Status (or error) of the last response of the tool."""
    responses = [
        part["functionResponse"]["response"]
        for event in events
        for part in event.get("content", {}).get("parts", [])
        if part.get("functionResponse", {}).get("name") == tool
    ]
    return str(responses[-1].get("status") or responses[-1].get("error"))


def _confirmed_call(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Name and args of the call awaiting confirmation (the Wave 4 translator reads them)."""
    (original,) = [
        part["functionCall"]["args"]["originalFunctionCall"]
        for event in events
        for part in event.get("content", {}).get("parts", [])
        if part.get("functionCall", {}).get("name") == CONFIRMATION_CALL
    ]
    return {"name": original["name"], "args": original["args"]}


REJECTED = "This tool call is rejected."


@pytest.mark.integration
@pytest.mark.parametrize(
    ("action", "confirmed", "expected"),
    [
        (RESERVATION, True, "created"),
        (RESERVATION, False, REJECTED),
        (VISITOR, True, "authorized"),
        (VISITOR, False, REJECTED),
    ],
)
def test_confirmation_answer_decides_the_write(
    tmp_path: Path, action: Action, confirmed: bool, expected: str
) -> None:
    events, created = asyncio.run(
        run_confirmation_flow(tmp_path, confirmed=confirmed, action=action)
    )

    assert created == int(confirmed)
    assert _outcome(events, action.tool) == expected
    assert _confirmed_call(events) == {"name": action.tool, "args": action.args}


@pytest.mark.integration
@pytest.mark.parametrize(("fixture", "confirmed"), [("s1_approved", True), ("s2_denied", False)])
def test_confirmation_flow_matches_recorded_events(
    tmp_path: Path, fixture: str, confirmed: bool
) -> None:
    events, created = asyncio.run(run_confirmation_flow(tmp_path, confirmed=confirmed))

    assert created == int(confirmed)
    recorded = json.loads((FIXTURES_DIR / f"{fixture}.json").read_text("utf-8"))
    assert _shape(events) == _shape(recorded)
    assert _outcome(events, RESERVATION.tool) == _outcome(recorded, RESERVATION.tool)
    assert _confirmed_call(events) == _confirmed_call(recorded)
