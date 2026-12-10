"""Internationalization (i18n) support for resident-facing messages."""

from aurora.infrastructure.i18n.keys import MessageKey
from aurora.infrastructure.i18n.loader import DEFAULT_LOCALE, SUPPORTED_LOCALES, load_catalog
from aurora.infrastructure.i18n.translator import Translator, get_translator, translate

__all__ = [
    "DEFAULT_LOCALE",
    "SUPPORTED_LOCALES",
    "MessageKey",
    "Translator",
    "get_translator",
    "load_catalog",
    "translate",
]
