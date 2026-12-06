"""Collapsed pill widget for LostPile."""

from __future__ import annotations

import time

from gi.repository import GLib, Gtk


def format_clock(clock_24h: bool = True, now: time.struct_time | None = None) -> str:
    """Format local wall-clock time for the collapsed pill."""
    current = now if now is not None else time.localtime()
    fmt = "%H:%M" if clock_24h else "%I:%M"
    return time.strftime(fmt, current)


class PillView(Gtk.Box):
    """Compact top-edge pill showing status dot and current time."""

    def __init__(self, cfg: dict):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        self.add_css_class("lostpile-pill")
        self.set_valign(Gtk.Align.CENTER)
        self.set_halign(Gtk.Align.CENTER)

        self.cfg = cfg
        self._minute_timer = 0

        self.dot = Gtk.Label(label="●")
        self.dot.add_css_class("lostpile-dot")

        self.clock = Gtk.Label()
        self.clock.add_css_class("lostpile-clock")

        self.append(self.dot)
        self.append(self.clock)

        self.connect("map", lambda *_: self._start_clock())
        self.connect("unmap", lambda *_: self._stop_clock())
        self.connect("destroy", lambda *_: self._stop_clock())
        self.refresh()

    def apply_config(self, cfg: dict) -> None:
        self.cfg = cfg
        self.refresh()

    def refresh(self) -> None:
        self.clock.set_label(format_clock(bool(self.cfg.get("clock_24h", True))))

    def _start_clock(self) -> None:
        self.refresh()
        self._arm_minute()

    def _stop_clock(self) -> None:
        if self._minute_timer:
            GLib.source_remove(self._minute_timer)
            self._minute_timer = 0

    def _arm_minute(self) -> None:
        self._stop_clock()
        delay = max(1, 60 - time.localtime().tm_sec)
        self._minute_timer = GLib.timeout_add_seconds(delay, self._on_minute)

    def _on_minute(self) -> bool:
        self.refresh()
        self._arm_minute()
        return False
