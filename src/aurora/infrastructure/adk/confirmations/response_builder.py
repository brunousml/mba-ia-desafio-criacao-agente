"""Builder for ADK confirmation FunctionResponse payloads (G1-08, C-10)."""

from __future__ import annotations

from google.genai import types

from aurora.infrastructure.adk.confirmations.constants import ADK_CONFIRMATION_TOOL_NAME


def build_confirmation_response(confirmation_id: str, confirmed: bool) -> types.Content:
    """Build the ADK FunctionResponse content for an explicit confirmation decision.

    This is the ONLY place in the codebase permitted to construct a FunctionResponse for
    `adk_request_confirmation` (enforced by G1-08 and static test C-10).
    """
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=confirmation_id,
                    name=ADK_CONFIRMATION_TOOL_NAME,
                    response={"confirmed": confirmed},
                )
            )
        ],
    )
