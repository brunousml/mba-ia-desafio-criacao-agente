"""Immutable message translator backed by locale catalogs."""

from __future__ import annotations

import functools
from collections.abc import Mapping
from dataclasses import dataclass

from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.loader import DEFAULT_LOCALE, load_catalog


@dataclass(frozen=True)
class Translator:
    """Resolve localized resident-facing messages by MessageKey."""

    locale: str
    _catalog: Mapping[MessageKey, str]

    def translate(self, key: MessageKey, **params: object) -> str:
        """Return the localized string for key, formatting optional named parameters."""
        template = self._catalog[key]
        return template.format(**params) if params else template


@functools.lru_cache(maxsize=8)
def get_translator(locale: str = DEFAULT_LOCALE) -> Translator:
    """Return a cached Translator bound to the given supported locale."""
    return Translator(locale=locale, _catalog=load_catalog(locale))


def translate(
    key: MessageKey,
    *,
    locale: str = DEFAULT_LOCALE,
    **params: object,
) -> str:
    """Convenience helper to translate a MessageKey for the given locale."""
    return get_translator(locale).translate(key, **params)
