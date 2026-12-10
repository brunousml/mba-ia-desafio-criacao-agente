"""Locale catalog loading and validation for i18n."""

from __future__ import annotations

import functools
import json
from collections.abc import Mapping
from importlib import resources
from types import MappingProxyType

from aurora.infrastructure.i18n.keys import MessageKey

DEFAULT_LOCALE = "pt-BR"
SUPPORTED_LOCALES: frozenset[str] = frozenset({"pt-BR"})


@functools.lru_cache(maxsize=8)
def load_catalog(locale: str = DEFAULT_LOCALE) -> Mapping[MessageKey, str]:
    """Load and validate the JSON message catalog for a supported locale."""
    if locale not in SUPPORTED_LOCALES:
        raise ValueError(
            f"Unsupported locale: {locale!r}. Supported locales: {sorted(SUPPORTED_LOCALES)}."
        )

    filename = f"{locale.replace('-', '_')}.json"
    catalog_path = resources.files("aurora.infrastructure.i18n").joinpath("locales", filename)
    raw_data: object = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, dict):
        raise ValueError(f"Invalid i18n catalog format for locale {locale!r}: expected object.")

    expected_keys = {key.value for key in MessageKey}
    actual_keys = set(raw_data.keys())
    missing = sorted(expected_keys - actual_keys)
    extra = sorted(actual_keys - expected_keys)
    if missing or extra:
        raise ValueError(
            f"Incomplete or mismatched i18n catalog for {locale!r}: "
            f"missing={missing}, extra={extra}."
        )

    validated: dict[MessageKey, str] = {}
    for key in MessageKey:
        value = raw_data[key.value]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"Invalid message value for key {key.value!r} in locale {locale!r}: "
                "expected non-empty string."
            )
        validated[key] = value

    return MappingProxyType(validated)
