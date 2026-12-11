"""Extraction helpers for ADK turn events (final reply text and model call counts)."""

from __future__ import annotations

from collections.abc import Sequence

from google.adk.events import Event

_USER_AUTHOR = "user"
_MODEL_ROLE = "model"


def extract_reply_text(events: Sequence[Event]) -> str:
    """Collect non-thought text parts from final agent response events."""
    texts: list[str] = []
    for event in events:
        if not event.is_final_response():
            continue
        if event.author == _USER_AUTHOR or event.content is None or not event.content.parts:
            continue
        for part in event.content.parts:
            if part.text and not part.thought:
                texts.append(part.text)
    return "\n".join(texts)


def count_model_calls(events: Sequence[Event]) -> int:
    """Count model-authored turns in a sequence of newly produced ADK events."""
    return sum(
        1
        for event in events
        if event.content is not None
        and event.content.role == _MODEL_ROLE
        and event.author != _USER_AUTHOR
    )
