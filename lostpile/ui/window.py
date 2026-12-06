"""Top-level Wayland LayerShell / GTK4 floating island window."""

from __future__ import annotations

import sys

from gi.repository import Gdk, Gtk, Gtk4LayerShell

from lostpile import APP_NAME, CLI_NAME
from lostpile.core.state import IslandState, Spring
from lostpile.ui.card import CardView
from lostpile.ui.pill import PillView


def select_monitor(display, connector: str):
    """Return the GdkMonitor matching ``connector`` name, or None if unset/missing."""
    target = (connector or "").strip()
    if not target or display is None:
        return None
    monitors = display.get_monitors()
    count = monitors.get_n_items() if hasattr(monitors, "get_n_items") else len(monitors)
    for idx in range(count):
        mon = monitors.get_item(idx) if hasattr(monitors, "get_item") else monitors[idx]
        if mon is not None and getattr(mon, "get_connector", lambda: "")() == target:
            return mon
    return None


def _first_monitor(display):
    if display is None:
        return None
    monitors = display.get_monitors()
    if monitors is None:
        return None
    count = monitors.get_n_items() if hasattr(monitors, "get_n_items") else len(monitors)
    if count <= 0:
        return None
    return monitors.get_item(0) if hasattr(monitors, "get_item") else monitors[0]


def resolve_layer(cfg: dict):
    """Map config layer string to the Gtk4LayerShell Layer enum."""
    return (
        Gtk4LayerShell.Layer.OVERLAY
        if cfg.get("layer") == "overlay"
        else Gtk4LayerShell.Layer.TOP
    )


class IslandWindow(Gtk.Window):
    """Single top-edge morphing surface switching cleanly between pill and card."""

    def __init__(self, app: Gtk.Application, cfg: dict):
        super().__init__(application=app, title=APP_NAME)
        self.set_decorated(False)
        self.set_resizable(False)
        self.add_css_class("lostpile-window")

        self.cfg = cfg
        self.state = IslandState("pill")
        self._layer_enabled = False
        self._spring = Spring(initial=0.0, stiffness=340.0, damping=30.0)
        self._tick_id = 0
        self._last_frame_us = 0
        self._from_size = (108.0, 36.0)
        self._to_size = (108.0, 36.0)

        self._configure_window()

        self.pill = PillView(cfg)
        self.card = CardView(cfg, on_close=self.collapse)

        self.stack = Gtk.Stack()
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(180)
        self.stack.add_named(self.pill, "pill")
        self.stack.add_named(self.card, "expanded")
        self.stack.set_visible_child_name("pill")

        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.EXTERNAL)
        self.scroller.set_propagate_natural_width(False)
        self.scroller.set_propagate_natural_height(False)
        self.scroller.set_hexpand(True)
        self.scroller.set_vexpand(True)
        self.scroller.set_child(self.stack)

        self.shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.shell.add_css_class("lostpile-shell")
        self.shell.set_overflow(Gtk.Overflow.HIDDEN)
        self.shell.set_halign(Gtk.Align.CENTER)
        self.shell.set_valign(Gtk.Align.START)
        self.shell.append(self.scroller)
        self.set_child(self.shell)

        self._attach_controllers()
        self._unsub_state = self.state.subscribe(self._on_mode_changed)
        self.connect("destroy", lambda *_: self._on_destroy())

        w, h = self._measure_widget(self.pill)
        self._apply_animated_size(w, h)

    def _configure_window(self) -> None:
        display = Gdk.Display.get_default()
        is_wayland = (
            display is not None and "wayland" in display.get_name().lower()
        )
        self._layer_enabled = bool(is_wayland and Gtk4LayerShell.is_supported())
        if self._layer_enabled:
            Gtk4LayerShell.init_for_window(self)
            Gtk4LayerShell.set_namespace(self, CLI_NAME)
            Gtk4LayerShell.set_anchor(self, Gtk4LayerShell.Edge.TOP, True)
            self._sync_layer_props()
        elif is_wayland:
            print(
                "lost-pile: gtk4-layer-shell unsupported on this compositor; falling back to floating window",
                file=sys.stderr,
            )

    def _sync_layer_props(self) -> None:
        if not self._layer_enabled:
            return
        Gtk4LayerShell.set_layer(self, resolve_layer(self.cfg))
        Gtk4LayerShell.set_margin(
            self, Gtk4LayerShell.Edge.TOP, int(self.cfg.get("margin_top", 6))
        )
        Gtk4LayerShell.set_exclusive_zone(
            self, -1 if self.cfg.get("overlap_panel", True) else 0
        )
        display = self.get_display() or Gdk.Display.get_default()
        mon = select_monitor(display, self.cfg.get("monitor", "")) or _first_monitor(
            display
        )
        if mon is not None:
            Gtk4LayerShell.set_monitor(self, mon)
        self._sync_keyboard_mode()

    def _sync_keyboard_mode(self) -> None:
        if not self._layer_enabled:
            return
        kbd = (
            Gtk4LayerShell.KeyboardMode.ON_DEMAND
            if self.state.mode == "expanded"
            else Gtk4LayerShell.KeyboardMode.NONE
        )
        Gtk4LayerShell.set_keyboard_mode(self, kbd)

    def _attach_controllers(self) -> None:
        left_click = Gtk.GestureClick(button=1)
        left_click.connect("released", self._on_left_click)
        self.add_controller(left_click)

        right_click = Gtk.GestureClick(button=3)
        right_click.connect("released", lambda *_: self.toggle())
        self.add_controller(right_click)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key_pressed)
        self.add_controller(keys)

    def _on_left_click(self, _gesture, _n_press, _x, _y) -> None:
        if self.state.mode == "pill":
            self.expand()

    def _on_key_pressed(self, _ctrl, keyval, _keycode, _mods) -> bool:
        if keyval == Gdk.KEY_Escape and self.state.mode == "expanded":
            self.collapse()
            return True
        return False

    def expand(self) -> None:
        self.state.expand()

    def collapse(self) -> None:
        self.state.collapse()

    def toggle(self) -> str:
        return self.state.toggle()

    def apply_config(self, cfg: dict) -> None:
        self.cfg = cfg
        self.pill.apply_config(cfg)
        self.card.apply_config(cfg)
        self._sync_layer_props()
        w, h = self._target_size_for_mode(self.state.mode)
        self._apply_animated_size(w, h)

    def _measure_widget(self, widget: Gtk.Widget) -> tuple[float, float]:
        _min_w, nat_w, _min_b, _nat_b = widget.measure(Gtk.Orientation.HORIZONTAL, -1)
        _min_h, nat_h, _min_bh, _nat_bh = widget.measure(
            Gtk.Orientation.VERTICAL, max(1, nat_w)
        )
        return float(max(80, nat_w)), float(max(32, nat_h))

    def _target_size_for_mode(self, mode: str) -> tuple[float, float]:
        return self._measure_widget(self.card if mode == "expanded" else self.pill)

    def _apply_animated_size(self, width: float, height: float) -> None:
        iw = max(1, round(width))
        ih = max(1, round(height))
        self.shell.set_size_request(iw, ih)
        self.queue_resize()

    def _on_mode_changed(self, mode: str) -> None:
        if mode == "expanded":
            self.shell.add_css_class("lostpile-shell--expanded")
            self.card.refresh()
        else:
            self.shell.remove_css_class("lostpile-shell--expanded")
        self.stack.set_visible_child_name(mode)
        self._sync_keyboard_mode()

        cur_w = float(self.shell.get_width() or self._to_size[0])
        cur_h = float(self.shell.get_height() or self._to_size[1])
        self._from_size = (cur_w, cur_h)
        self._to_size = self._target_size_for_mode(mode)

        self._spring.reset(0.0)
        self._spring.set_target(1.0)
        self._start_tick()

    def _start_tick(self) -> None:
        if self._tick_id:
            return
        self._last_frame_us = 0
        self._tick_id = self.add_tick_callback(self._on_tick)

    def _stop_tick(self) -> None:
        if self._tick_id:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0
            self._last_frame_us = 0

    def _on_tick(self, _widget, frame_clock: Gdk.FrameClock) -> bool:
        now_us = frame_clock.get_frame_time()
        dt = (
            (now_us - self._last_frame_us) / 1_000_000.0
            if self._last_frame_us > 0
            else 1.0 / 60.0
        )
        self._last_frame_us = now_us

        progress, settled = self._spring.step(dt)
        w = self._from_size[0] + (self._to_size[0] - self._from_size[0]) * progress
        h = self._from_size[1] + (self._to_size[1] - self._from_size[1]) * progress
        self._apply_animated_size(w, h)

        if settled:
            self._tick_id = 0
            self._last_frame_us = 0
            return False
        return True

    def _on_destroy(self) -> None:
        self._stop_tick()
        self._unsub_state()
