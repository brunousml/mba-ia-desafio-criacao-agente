"""Wave 2 tools driven by a real ADK Runner, plus the recorded event fixtures."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from confirmation_flow import CONFIRMATION_CALL, FIXTURES_DIR, run_confirmation_flow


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


@pytest.mark.integracao
@pytest.mark.parametrize(("fixture", "confirmed"), [("s1_aprovado", True), ("s2_negado", False)])
def test_confirmation_flow_matches_recorded_events(
    tmp_path: Path, fixture: str, confirmed: bool
) -> None:
    events, created = asyncio.run(run_confirmation_flow(tmp_path, confirmed=confirmed))

    assert created == int(confirmed)
    recorded = json.loads((FIXTURES_DIR / f"{fixture}.json").read_text("utf-8"))
    assert _shape(events) == _shape(recorded)
    assert any(name == CONFIRMATION_CALL for _, _, name in _shape(recorded))
