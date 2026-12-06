"""Pomodoro focus timer and checklist controller mixin for Expanded."""

from __future__ import annotations

from gi.repository import Gio, GLib, Gtk, Pango

from ledgepill.ui.panels import (
    _clear_children,
    _icon_btn,
    _section_title,
    _set_css_class,
)

POMODORO = 25 * 60


class _ExpandedTimerMixin:
    def _build_timer_tile(self) -> Gtk.Box:
        """Build the Pomodoro focus timer bar and presets/checklist popover."""
        self.timer_tile = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.timer_tile.add_css_class("tile")
        self.timer_tile.add_css_class("tile--slim")
        self.timer_phase = Gtk.Label(label="Focus · 1/4", xalign=0, hexpand=True)
        self.timer_phase.add_css_class("tile-sub")
        self.timer_phase.set_ellipsize(Pango.EllipsizeMode.END)
        phase_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        phase_row.append(self.timer_phase)
        phase_chev = Gtk.Image.new_from_icon_name("pan-down-symbolic")
        phase_chev.set_pixel_size(10)
        phase_row.append(phase_chev)

        self.timer_menu_btn = Gtk.MenuButton()
        self.timer_menu_btn.add_css_class("timer-phase-btn")
        self.timer_menu_btn.set_hexpand(True)
        self.timer_menu_btn.set_child(phase_row)
        self.timer_menu_btn.set_tooltip_text("Timer presets & Focus checklist")
        self.timer_popover = Gtk.Popover()
        pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        pop_box.set_size_request(250, -1)
        pop_box.append(_section_title("Timer presets"))
        preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        preset_row.set_homogeneous(True)
        for p_lbl, p_min, p_focus in (
            ("15m", 15, True),
            ("25m", 25, True),
            ("45m", 45, True),
            ("5m", 5, False),
            ("15m ✦", 15, False),
        ):
            pb = Gtk.Button(label=p_lbl)
            pb.add_css_class("panel-row-btn")
            pb.connect(
                "clicked",
                lambda _b, m=p_min, f=p_focus: self._start_preset_timer(m, f),
            )
            preset_row.append(pb)
        pop_box.append(preset_row)

        if self.todos is not None and self.cfg.get("modules", {}).get("todos", True):
            t_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            t_lbl = _section_title("Focus checklist")
            t_lbl.set_hexpand(True)
            t_clr = Gtk.Button(label="Clear done")
            t_clr.add_css_class("list-clear-btn")
            t_clr.connect("clicked", lambda *_: self.todos.clear_done())
            t_hdr.append(t_lbl)
            t_hdr.append(t_clr)
            self.todo_entry = Gtk.Entry(placeholder_text="Add focus task…")
            self.todo_entry.add_css_class("ai-entry")
            self.todo_entry.connect("activate", self._on_add_todo)
            self.todo_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            self.todo_empty = Gtk.Label(label="No focus tasks yet", xalign=0)
            self.todo_empty.add_css_class("empty-hint")
            pop_box.append(t_hdr)
            pop_box.append(self.todo_entry)
            pop_box.append(self.todo_box)
            pop_box.append(self.todo_empty)
            hid = self.todos.connect("changed", lambda *_: self._refresh_todos())
            if hasattr(self, "_sig_conns"):
                self._sig_conns.append((self.todos, hid))

        self.timer_popover.set_child(pop_box)
        self.timer_menu_btn.set_popover(self.timer_popover)

        self.timer_label = Gtk.Label(label="25:00", xalign=1)
        self.timer_label.add_css_class("timer-readout")
        self.timer_toggle = Gtk.Button()
        self.timer_toggle.add_css_class("tile-btn")
        self.timer_toggle.set_icon_name("media-playback-start-symbolic")
        self.timer_toggle.connect("clicked", self._on_timer_toggle)
        timer_reset = Gtk.Button()
        timer_reset.add_css_class("tile-btn")
        timer_reset.set_icon_name("view-refresh-symbolic")
        timer_reset.connect("clicked", self._on_timer_reset)
        self.timer_tile.append(self.timer_menu_btn)
        self.timer_tile.append(self.timer_label)
        self.timer_tile.append(self.timer_toggle)
        self.timer_tile.append(timer_reset)

        self.timer_left = POMODORO
        self.timer_running = False
        self.timer_is_focus = True
        self.focus_rounds = 0
        self._timer_src = 0
        return self.timer_tile

    def _sync_focus_dnd(self, active_focus: bool):
        if not self.cfg.get("focus_auto_dnd", False):
            return
        self.set_dnd_state(active_focus)
        if self.notifier is not None:
            self.notifier.set_dnd(active_focus)
        if self.on_dnd_change:
            self.on_dnd_change(active_focus)

    def _on_timer_toggle(self, *_):
        self.timer_running = not self.timer_running
        if self.timer_running and not self._timer_src:
            self._timer_src = GLib.timeout_add_seconds(1, self._timer_tick)
        self._sync_focus_dnd(self.timer_running and self.timer_is_focus)
        self._sync_timer_ui()

    def _on_timer_reset(self, *_):
        was_focus = self.timer_running and self.timer_is_focus
        self.timer_running = False
        self.timer_left = POMODORO
        self.timer_is_focus = True
        self.focus_rounds = 0
        if self._timer_src:
            GLib.source_remove(self._timer_src)
            self._timer_src = 0
        if was_focus:
            self._sync_focus_dnd(False)
        self._sync_timer_ui()

    def control_timer(self, action: str, minutes=None) -> dict:
        """Control the focus timer from keyboard/AI commands."""
        if action == "start":
            if not self.timer_running:
                self._on_timer_toggle()
            return {"ok": True, "running": True, "seconds": self.timer_left}
        if action == "pause":
            if self.timer_running:
                self._on_timer_toggle()
            return {"ok": True, "running": False, "seconds": self.timer_left}
        if action == "reset":
            self._on_timer_reset()
            return {"ok": True, "running": False, "seconds": self.timer_left}
        if action == "set_minutes":
            if isinstance(minutes, bool) or not isinstance(minutes, (int, float)):
                return {"ok": False, "error": "minutes must be a number"}
            mins = max(1, min(180, int(minutes)))
            self.timer_is_focus = True
            self.timer_left = mins * 60
            if not self.timer_running:
                self._on_timer_toggle()
            else:
                self._sync_timer_ui()
            return {"ok": True, "running": True, "minutes": mins}
        return {"ok": False, "error": f"Unknown timer action '{action}'"}

    def _timer_tick(self):
        if not self.timer_running:
            self._timer_src = 0
            return False
        self.timer_left -= 1
        if self.timer_left <= 0:
            self.timer_left = 0
            completed_focus = self.timer_is_focus
            if self.cfg.get("pomodoro_auto_cycle", False):
                if completed_focus:
                    self.focus_rounds += 1
                    self.timer_is_focus = False
                    self.timer_left = 15 * 60 if self.focus_rounds % 4 == 0 else 5 * 60
                else:
                    self.timer_is_focus = True
                    self.timer_left = POMODORO
                self.timer_running = True
                self._sync_focus_dnd(self.timer_is_focus)
                self._notify_done(completed_focus)
                self._sync_timer_ui()
                return True
            self.timer_running = False
            self._timer_src = 0
            if completed_focus:
                self._sync_focus_dnd(False)
            self._notify_done(completed_focus)
            self._sync_timer_ui()
            return False
        self._sync_timer_ui()
        return True

    def _sync_timer_ui(self):
        m, s = divmod(self.timer_left, 60)
        text = f"{m:02d}:{s:02d}"
        self.timer_label.set_label(text)
        if self.timer_is_focus:
            base = f"Focus · {self.focus_rounds % 4 + 1}/4"
            active = self.todos.active_task() if self.todos is not None else ""
            if active:
                self.timer_phase.set_label(f"Focus · {active}")
                self.timer_tile.set_tooltip_text(f"{base} — {active}")
            else:
                self.timer_phase.set_label(base)
                self.timer_tile.set_tooltip_text("")
        elif self.focus_rounds and self.focus_rounds % 4 == 0:
            self.timer_phase.set_label("Long break")
        else:
            self.timer_phase.set_label("Short break")
        self.timer_toggle.set_icon_name(
            "media-playback-pause-symbolic"
            if self.timer_running
            else "media-playback-start-symbolic"
        )
        _set_css_class(self.timer_tile, "tile--timer-running", self.timer_running)
        if self.on_timer_change:
            self.on_timer_change(text if self.timer_running else None)

    def _start_preset_timer(self, minutes: int, is_focus: bool):
        self.timer_is_focus = bool(is_focus)
        self.timer_left = max(60, int(minutes) * 60)
        if hasattr(self, "timer_popover"):
            self.timer_popover.popdown()
        if not self.timer_running:
            self._on_timer_toggle()
        else:
            self._sync_timer_ui()

    def _on_add_todo(self, entry: Gtk.Entry):
        txt = entry.get_text().strip()
        if txt and self.todos is not None and self.todos.add(txt):
            entry.set_text("")

    def _refresh_todos(self):
        if self.todos is None or not hasattr(self, "todo_box"):
            return
        _clear_children(self.todo_box)
        items = list(self.todos.items)
        self.todo_empty.set_visible(not items)
        for idx, item in enumerate(items[:8]):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            chk = Gtk.CheckButton()
            chk.set_active(bool(item.get("done")))
            chk.connect(
                "toggled", lambda _c, i=idx: self.todos and self.todos.toggle(i)
            )
            lbl = Gtk.Label(label=item.get("text", ""), xalign=0, hexpand=True)
            lbl.add_css_class("tile-sub" if item.get("done") else "list-title")
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            lbl.set_max_width_chars(24)
            rm = _icon_btn("window-close-symbolic", "Remove task")
            rm.connect("clicked", lambda _b, i=idx: self.todos and self.todos.remove(i))
            row.append(chk)
            row.append(lbl)
            row.append(rm)
            self.todo_box.append(row)
        self._sync_timer_ui()

    def _notify_done(self, completed_focus: bool):
        app = Gio.Application.get_default()
        if app:
            note = Gio.Notification.new(
                "Focus round complete" if completed_focus else "Break complete"
            )
            note.set_body(
                "Focus session complete — take a break."
                if completed_focus
                else "Break time is over — start a focus round."
            )
            app.send_notification("pomodoro", note)
