"""Classification and status extraction for transient LLM/provider transport errors."""

from __future__ import annotations

import sys

import httpx
from google.genai import errors as genai_errors


def is_model_unavailable_error(exc: BaseException) -> bool:
    """Return True for transient LLM/provider transport errors that map to HTTP 503."""
    if isinstance(
        exc,
        (
            genai_errors.APIError,
            httpx.TimeoutException,
            httpx.ConnectError,
            TimeoutError,
        ),
    ):
        return True
    litellm_mod = sys.modules.get("litellm")
    if litellm_mod is not None:
        litellm_exc = getattr(getattr(litellm_mod, "exceptions", None), "APIError", None)
        if isinstance(litellm_exc, type) and isinstance(exc, litellm_exc):
            return True
    return False


def extract_error_status_code(exc: BaseException) -> str:
    """Return the provider HTTP/error status code as a string, or '-' when unavailable."""
    code = getattr(exc, "code", None)
    if code is None:
        code = getattr(exc, "status_code", None)
    return str(code) if code is not None else "-"
