"""Minimal expanded card widget for Step 1 of LostPile."""

from __future__ import annotations

import time
from collections.abc import Callable

from gi.repository import GLib, Gtk

from lostpile import APP_NAME
from lostpile.ui.pill import format_clock


class CardView(Gtk.Box):
    """Minimal expanded island card with clock/date and clean dismiss control."""

    def __init__(self, cfg: dict, on_close: Callable[[], None]):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.add_css_class("lostpile-card")
        self.set_size_request(360, -1)

        self.cfg = cfg
        self._on_close = on_close
        self._minute_timer = 0

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        dot = Gtk.Label(label="●")
        dot.add_css_class("lostpile-dot")
        brand = Gtk.Label(label=APP_NAME)
        brand.add_css_class("lostpile-brand")

        self.date_label = Gtk.Label()
        self.date_label.add_css_class("lostpile-date")
        self.date_label.set_hexpand(True)
        self.date_label.set_halign(Gtk.Align.END)

        close_btn = Gtk.Button(label="×")
        close_btn.add_css_class("lostpile-close")
        close_btn.set_tooltip_text("Collapse (Esc)")
        close_btn.connect("clicked", lambda *_: self._on_close())

        header.append(dot)
        header.append(brand)
        header.append(self.date_label)
        header.append(close_btn)

        self.time_label = Gtk.Label()
        self.time_label.add_css_class("lostpile-card-time")
        self.time_label.set_halign(Gtk.Align.START)

        pile_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        pile_box.add_css_class("lostpile-pile-box")
        pile_title = Gtk.Label(label="Pile ready")
        pile_title.add_css_class("lostpile-pile-title")
        pile_title.set_halign(Gtk.Align.START)
        pile_sub = Gtk.Label(
            label="Base Dynamic Island shell is active. Media, peeks, and file shelf come next."
        )
        pile_sub.add_css_class("lostpile-pile-sub")
        pile_sub.set_halign(Gtk.Align.START)
        pile_sub.set_wrap(True)
        pile_box.append(pile_title)
        pile_box.append(pile_sub)

        self.append(header)
        self.append(self.time_label)
        self.append(pile_box)

        self.connect("map", lambda *_: self._start_clock())
        self.connect("unmap", lambda *_: self._stop_clock())
        self.connect("destroy", lambda *_: self._stop_clock())
        self.refresh()

    def apply_config(self, cfg: dict) -> None:
        self.cfg = cfg
        self.refresh()

    def refresh(self) -> None:
        now = time.localtime()
        self.time_label.set_label(
            format_clock(bool(self.cfg.get("clock_24h", True)), now=now)
        )
        self.date_label.set_label(time.strftime("%a, %b %d", now))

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
