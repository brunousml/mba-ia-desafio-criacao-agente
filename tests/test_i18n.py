"""Unit tests for the pt-BR i18n catalog, translator, and safe_tool integration."""

from __future__ import annotations

import inspect
from typing import Any

import pytest

from aurora.domain.exceptions import DatabaseLockTimeoutError, SessionMissingApartmentError
from aurora.infrastructure.adk.tools.safe_tool import safe_tool
from aurora.infrastructure.i18n import (
    DEFAULT_LOCALE,
    SUPPORTED_LOCALES,
    MessageKey,
    Translator,
    get_translator,
    load_catalog,
    translate,
)

pytestmark = pytest.mark.unit


def test_default_and_supported_locales_are_pt_br_only() -> None:
    assert DEFAULT_LOCALE == "pt-BR"
    assert set(SUPPORTED_LOCALES) == {"pt-BR"}


def test_pt_br_catalog_covers_all_message_keys() -> None:
    catalog = load_catalog("pt-BR")
    assert set(catalog.keys()) == set(MessageKey)
    for key in MessageKey:
        assert isinstance(catalog[key], str)
        assert catalog[key].strip()


def test_translate_resolves_known_keys_and_rejects_unsupported_locale() -> None:
    assert translate(MessageKey.TOOL_SESSION_INVALID) == "Sessão inválida."
    assert translate(MessageKey.TOOL_RESERVATION_DATE_UNAVAILABLE) == (
        "Data indisponível para esta área."
    )

    with pytest.raises(ValueError, match="Unsupported locale"):
        get_translator("en-US")


def test_translator_supports_named_parameter_formatting() -> None:
    custom = Translator(
        locale="pt-BR",
        _catalog={MessageKey.TOOL_SESSION_INVALID: "Sessão {session_id} inválida."},
    )
    assert custom.translate(MessageKey.TOOL_SESSION_INVALID, session_id="abc") == (
        "Sessão abc inválida."
    )


def test_safe_tool_with_custom_translator_preserves_signature() -> None:
    custom = Translator(
        locale="pt-BR",
        _catalog={
            MessageKey.TOOL_SESSION_INVALID: "Sessão customizada inválida.",
            MessageKey.TOOL_TEMPORARY_ERROR: "Erro temporário customizado.",
        },
    )

    @safe_tool(translator=custom)
    def missing_session(area: str, date: str) -> dict[str, Any]:
        raise SessionMissingApartmentError("missing")

    @safe_tool(translator=custom)
    def locked_tool() -> dict[str, Any]:
        raise DatabaseLockTimeoutError("locked")

    assert list(inspect.signature(missing_session).parameters) == ["area", "date"]
    assert missing_session("quadra", "2030-05-01") == {
        "status": "error",
        "message": "Sessão customizada inválida.",
    }
    assert locked_tool() == {
        "status": "temporary_error",
        "message": "Erro temporário customizado.",
    }
