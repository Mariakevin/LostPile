"""Bundled display and data fonts for the Archive Instrument UI."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtGui

_FONT_DIR = Path(__file__).with_name("fonts")
_FONT_FILES = (
    "InstrumentSerif-Regular.ttf",
    "IBMPlexMono-Regular.ttf",
    "IBMPlexMono-Medium.ttf",
    "IBMPlexMono-SemiBold.ttf",
)
_FALLBACK = ("Instrument Serif", "IBM Plex Mono")

_cached_families: tuple[str, str] | None = None


def ensure_fonts() -> tuple[str, str]:
    """Register bundled fonts once and return ``(display_family, mono_family)``.

    QFontDatabase needs a live QGuiApplication, so callers without one get the
    canonical family names instead of an exception. Missing or rejected font
    files are ignored; the fallback names always remain valid.
    """
    global _cached_families
    if _cached_families is not None:
        return _cached_families

    if QtGui.QGuiApplication.instance() is None:
        return _FALLBACK

    families = list(_FALLBACK)
    for index, filename in enumerate(_FONT_FILES):
        font_id = QtGui.QFontDatabase.addApplicationFont(str(_FONT_DIR / filename))
        if font_id < 0:
            continue
        loaded = QtGui.QFontDatabase.applicationFontFamilies(font_id)
        if not loaded:
            continue
        slot = 0 if index == 0 else 1
        families[slot] = loaded[0]

    _cached_families = (families[0], families[1])
    return _cached_families
