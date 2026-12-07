"""Single-instance Qt 6 Quick + GLib D-Bus application entry for LostPile."""

from __future__ import annotations

import signal
import sys

from gi.repository import Gio, GLib
from PySide6 import QtCore, QtGui, QtQml

from lostpile import APP_ID, APP_NAME, CLI_NAME, __version__
from lostpile.core import config
from lostpile.core.peek_queue import PeekEvent
from lostpile.services import (
    AccentService,
    CursorService,
    MprisService,
    NotifyService,
    OsdService,
    PowerService,
    TrackState,
    normalize_cursor,
)
from lostpile.ui.bridge import select_screen
from lostpile.ui.icons import TintedIconProvider
from lostpile.ui.window import IslandWindow

CLI_OPTIONS: tuple[tuple[str, str, str, GLib.OptionArg], ...] = (
    ("toggle", "t", "Expand or collapse the island", GLib.OptionArg.NONE),
    ("settings", "s", "Open or close the preferences window", GLib.OptionArg.NONE),
    ("dnd", "d", "Toggle Do Not Disturb", GLib.OptionArg.NONE),
    ("notify", "n", "Push a peek notification", GLib.OptionArg.STRING),
    ("smoke-test", "\0", "Start the UI briefly and exit", GLib.OptionArg.NONE),
    ("quit", "q", "Quit a running instance", GLib.OptionArg.NONE),
    ("version", "v", "Print version", GLib.OptionArg.NONE),
)


def _has_version_flag(argv: list[str]) -> bool:
    """Return True only when -v/--version appears as an option flag, not an option value."""
    skip_next = False
    for arg in argv:
        if skip_next:
            skip_next = False
            continue
        if arg == "--":
            break
        if arg in ("-n", "--notify"):
            skip_next = True
            continue
        if arg in ("-v", "--version"):
            return True
    return False


def _has_help_flag(argv: list[str]) -> bool:
    """Return True only when -h/--help appears as an option flag, not an option value."""
    skip_next = False
    for arg in argv:
        if skip_next:
            skip_next = False
            continue
        if arg == "--":
            break
        if arg in ("-n", "--notify"):
            skip_next = True
            continue
        if arg in ("-h", "--help", "--help-all"):
            return True
    return False


def _format_help() -> str:
    lines = [f"Usage:\n  {CLI_NAME} [OPTION...]\n\nApplication Options:"]
    for opt, short, desc, arg_type in CLI_OPTIONS:
        sflag = f"-{short}, " if short != "\0" else "    "
        lflag = f"--{opt}=TEXT" if arg_type == GLib.OptionArg.STRING else f"--{opt}"
        lines.append(f"  {sflag}{lflag:<22} {desc}")
    return "\n".join(lines) + "\n"


def resolve_active_accent(
    cfg: dict, track_accent: str | None = None, system_accent: str | None = None
) -> str:
    """Resolve effective hex accent from accent_mode, artwork, desktop theme, and fallback."""
    fallback = config.normalize_hex_color(cfg.get("accent"), config.DEFAULTS["accent"])
    mode = cfg.get("accent_mode", "auto")
    art = config.normalize_hex_color(track_accent, "")
    system = config.normalize_hex_color(system_accent, "")

    if mode == "manual":
        return fallback
    if mode == "artwork":
        return art or fallback
    if mode == "system":
        return system or fallback
    return art or system or fallback


class LostPileApp(Gio.Application):
    """Single-instance D-Bus controller running on Qt 6's GLib-backed event loop."""

    def __init__(self, qt_app: QtGui.QGuiApplication | None = None):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self._qt_app = qt_app
        self._qml_engine: QtQml.QQmlApplicationEngine | None = None
        self.cfg: dict = {}
        self.window: IslandWindow | None = None
        self.settings_win = None
        self._signal_sources: list[int] = []
        self._smoke_timer: int = 0
        self._holding = False

        self._track_accent: str = ""
        self._system_accent: str = ""
        self._resolved_accent: str = ""

        self.accent: AccentService | None = None
        self.cursor: CursorService | None = None
        self.mpris: MprisService | None = None
        self.power: PowerService | None = None
        self.osd: OsdService | None = None
        self.notify: NotifyService | None = None

        for opt, short, desc, arg_type in CLI_OPTIONS:
            self.add_main_option(
                opt,
                ord(short) if short != "\0" else 0,
                GLib.OptionFlags.NONE,
                arg_type,
                desc,
                "TEXT" if arg_type == GLib.OptionArg.STRING else None,
            )

    def _ensure_engine(self) -> QtQml.QQmlApplicationEngine:
        if self._qml_engine is None:
            eng = QtQml.QQmlApplicationEngine()
            eng.addImageProvider("lpicon", TintedIconProvider())
            self._qml_engine = eng
        return self._qml_engine

    def do_command_line(self, cmdline) -> int:
        opts = cmdline.get_options_dict()
        if opts.contains("version"):
            cmdline.print_literal(f"{CLI_NAME} {__version__}\n")
            return 0
        if opts.contains("quit"):
            self.request_quit()
            return 0

        self.do_activate()

        if opts.contains("smoke-test"):
            if self._smoke_timer:
                GLib.source_remove(self._smoke_timer)
            self._smoke_timer = GLib.timeout_add(300, self._quit_smoke)
            return 0
        if opts.contains("dnd"):
            self._set_dnd(not bool(self.cfg.get("dnd", False)))
        if opts.contains("settings"):
            self.open_settings()
        if opts.contains("toggle") and self.window is not None:
            self.window.toggle()
        if opts.contains("notify") and self.window is not None:
            val = opts.lookup_value("notify", GLib.VariantType.new("s"))
            text = val.get_string().strip() if val is not None else ""
            if text:
                self._push_custom_peek("CLI", text)
        return 0

    def apply_local_args(self, args: list[str]) -> int:
        """Apply CLI flags directly on the primary instance before starting Qt loop."""
        it = iter(args)
        quit_req = False
        smoke = False
        dnd = False
        settings = False
        toggle = False
        notify_text = ""

        for arg in it:
            if arg in ("-q", "--quit"):
                quit_req = True
            elif arg == "--smoke-test":
                smoke = True
            elif arg in ("-d", "--dnd"):
                dnd = True
            elif arg in ("-s", "--settings"):
                settings = True
            elif arg in ("-t", "--toggle"):
                toggle = True
            elif arg in ("-n", "--notify"):
                notify_text = next(it, "").strip()
            elif arg.startswith("--notify="):
                notify_text = arg.split("=", 1)[1].strip()

        if quit_req:
            return 0

        self.do_activate()
        if smoke:
            if self._smoke_timer:
                GLib.source_remove(self._smoke_timer)
            self._smoke_timer = GLib.timeout_add(350, self._quit_smoke)
            return -1
        if dnd:
            self._set_dnd(not bool(self.cfg.get("dnd", False)))
        if settings:
            self.open_settings()
        if toggle and self.window is not None:
            self.window.toggle()
        if notify_text and self.window is not None:
            self._push_custom_peek("CLI", notify_text)
        return -1

    def do_activate(self) -> None:
        self.cfg = config.load()
        self._refresh_accent(force=True)
        if self.window is None:
            engine = self._ensure_engine()
            self.window = IslandWindow(
                engine,
                self.cfg,
                on_toggle_dnd=lambda: self._set_dnd(not bool(self.cfg.get("dnd", False))),
                on_open_settings=self.open_settings,
                on_media_action=self._on_media_action,
                on_query_position=self._on_query_position,
                on_seek=self._on_media_seek,
                on_eyes_active=self._sync_cursor_watcher,
            )
            self._install_unix_signals()
            self._sync_services()
            self._refresh_accent(force=True)
            self.window.present()
            self._sync_cursor_watcher(self.window.eyes_active)
        else:
            self._apply_settings(self.cfg)
            if not self.window.get_visible():
                self.window.present()

    def request_quit(self) -> None:
        self.shutdown_services()
        if self._holding:
            self._holding = False
            try:
                self.release()
            except GLib.Error:
                pass
        if self._qt_app is not None:
            self._qt_app.quit()

    def shutdown_services(self) -> None:
        ctx = GLib.MainContext.default()
        if self._smoke_timer:
            if ctx.find_source_by_id(self._smoke_timer) is not None:
                GLib.source_remove(self._smoke_timer)
            self._smoke_timer = 0
        for src_id in self._signal_sources:
            if ctx.find_source_by_id(src_id) is not None:
                GLib.source_remove(src_id)
        self._signal_sources.clear()

        for svc in (
            self.accent,
            self.cursor,
            self.mpris,
            self.power,
            self.osd,
            self.notify,
        ):
            if svc is not None:
                svc.stop()

        if self.settings_win is not None:
            self.settings_win.close()
            self.settings_win = None
        if self.window is not None:
            self.window.close()
            self.window = None

    def _install_unix_signals(self) -> None:
        if self._signal_sources or not hasattr(GLib, "unix_signal_add"):
            return
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                src = GLib.unix_signal_add(
                    GLib.PRIORITY_HIGH,
                    sig,
                    lambda *_: (self.request_quit(), GLib.SOURCE_REMOVE)[1],
                )
                self._signal_sources.append(src)
            except (GLib.Error, TypeError, ValueError):
                pass

    def _quit_smoke(self) -> bool:
        self._smoke_timer = 0
        self.request_quit()
        return False

    def _refresh_accent(self, force: bool = False) -> None:
        resolved = resolve_active_accent(
            self.cfg, self._track_accent, self._system_accent
        )
        if not force and resolved == self._resolved_accent:
            return
        self._resolved_accent = resolved
        if self.window is not None:
            self.window.set_accent(resolved)
        if self.settings_win is not None:
            self.settings_win.set_active_accent(resolved)

    def _sync_services(self) -> None:
        mods = self.cfg.get("modules", {})
        want_sys_accent = self.cfg.get("accent_mode", "auto") in ("auto", "system")

        if want_sys_accent:
            if self.accent is None:
                self.accent = AccentService(self._on_system_accent)
            self.accent.start()
            if self.accent.system_accent:
                self._system_accent = self.accent.system_accent
        elif self.accent is not None:
            self.accent.stop()
            self._system_accent = ""

        if mods.get("media", True):
            if self.mpris is None:
                self.mpris = MprisService(self._on_track_change)
            self.mpris.start()
        elif self.mpris is not None:
            self.mpris.stop()
            self._on_track_change(None)

        if mods.get("battery", True):
            if self.power is None:
                self.power = PowerService(self._on_power_change)
            self.power.start()
        elif self.power is not None:
            self.power.stop()
            if self.window is not None:
                self.window.set_battery(-1.0, False)

        if mods.get("osd", True):
            if self.osd is None:
                self.osd = OsdService(self._on_volume_change, self._on_brightness_change)
            self.osd.start()
        elif self.osd is not None:
            self.osd.stop()

        if mods.get("notifications", True):
            if self.notify is None:
                self.notify = NotifyService(self._on_notification)
            self.notify.start()
        elif self.notify is not None:
            self.notify.stop()

    def _apply_settings(self, new_cfg: dict) -> None:
        self.cfg = new_cfg
        self._sync_services()
        self._refresh_accent(force=True)
        if self.window is not None:
            self.window.apply_config(new_cfg)
            self._sync_cursor_watcher(self.window.eyes_active)

    def _monitor_geometry(self) -> tuple[float, float, float, float, int]:
        screens = QtGui.QGuiApplication.screens()
        scr = (
            select_screen(screens, self.cfg.get("monitor", ""))
            or (screens[0] if screens else None)
        )
        mx, my, mw, mh = 0.0, 0.0, 1920.0, 1080.0
        if scr is not None and hasattr(scr, "geometry"):
            geo = scr.geometry()
            mx = float(geo.x())
            my = float(geo.y())
            mw = float(max(1, geo.width()))
            mh = float(max(1, geo.height()))
        margin_top = (
            0
            if self.cfg.get("shape") == "notch"
            else int(self.cfg.get("margin_top", 0))
        )
        return mx, my, mw, mh, margin_top

    def _sync_cursor_watcher(self, active: bool) -> None:
        want = active and bool(self.cfg.get("modules", {}).get("eyes", True))
        if not want or self.window is None:
            if self.cursor is not None:
                self.cursor.stop()
            if self.window is not None:
                self.window.set_global_cursor_active(False)
            return
        if self.cursor is None:
            self.cursor = CursorService(
                on_moved=self._on_global_cursor_moved,
                on_active_changed=lambda ok: (
                    self.window and self.window.set_global_cursor_active(ok)
                ),
            )
        self.cursor.start()

    def _on_global_cursor_moved(self, gx: float, gy: float) -> None:
        if self.window is None:
            return
        mx, my, mw, mh, margin_top = self._monitor_geometry()
        nx, ny = normalize_cursor(gx, gy, mx, my, mw, mh, margin_top)
        self.window.set_global_cursor(nx, ny)

    def _set_dnd(self, enabled: bool) -> None:
        self.cfg["dnd"] = bool(enabled)
        config.save(self.cfg)
        if self.window is not None:
            self.window.apply_config(self.cfg)
        if self.settings_win is not None:
            self.settings_win.sync_external_config(self.cfg)

    def open_settings(self) -> None:
        main_win = getattr(self, "window", None)
        if self.settings_win is not None:
            win = self.settings_win
            self.settings_win = None
            if main_win is not None:
                main_win.set_settings_open(False)
            win.close()
            return
        from lostpile.ui.settings import SettingsWindow

        win = SettingsWindow(
            self._ensure_engine(),
            self.cfg,
            on_apply=self._apply_settings,
            on_closed=self._on_settings_closed,
            active_accent=self._resolved_accent,
        )
        self.settings_win = win
        if main_win is not None:
            main_win.set_settings_open(True)
        win.present()

    def _on_settings_closed(self) -> None:
        self.settings_win = None
        main_win = getattr(self, "window", None)
        if main_win is not None:
            main_win.set_settings_open(False)

    # -- Service callbacks --------------------------------------------------

    def _on_system_accent(self, color: str | None) -> None:
        self._system_accent = color or ""
        self._refresh_accent()

    def _on_track_change(self, track: TrackState | None) -> None:
        self._track_accent = track.art_accent if track is not None else ""
        self._refresh_accent()
        if self.window is not None:
            self.window.set_track(track)

    def _on_media_action(self, action: str) -> None:
        if self.mpris is None:
            return
        if action == "play_pause":
            self.mpris.play_pause()
        elif action == "next":
            self.mpris.next()
        elif action == "previous":
            self.mpris.previous()

    def _on_query_position(self, callback) -> None:
        if self.mpris is not None:
            self.mpris.get_position(callback)

    def _on_media_seek(
        self, track_id: str, position_us: int, current_pos_us: int = 0
    ) -> None:
        if self.mpris is not None:
            self.mpris.seek_to(track_id, position_us, current_pos_us)

    def _on_power_change(self, percent: float, charging: bool, should_peek: bool) -> None:
        if self.window is None:
            return
        self.window.set_battery(percent, charging)
        if not should_peek:
            return
        title = f"Charging · {percent:.0f}%" if charging else f"Battery Low · {percent:.0f}%"
        icon = "battery-charging-symbolic" if charging else "battery-caution-symbolic"
        self.window.push_peek(
            PeekEvent(
                key="power",
                icon=icon,
                title=title,
                progress=percent / 100.0,
                priority=75,
                duration=float(self.cfg.get("peek_seconds", 2.4)),
            )
        )

    def _on_volume_change(self, percent: int, muted: bool, should_peek: bool) -> None:
        if (
            self.window is None
            or not should_peek
            or not self.cfg.get("modules", {}).get("osd", True)
        ):
            return
        if muted:
            icon = "audio-volume-muted-symbolic"
            title = "Muted"
        elif percent < 34:
            icon = "audio-volume-low-symbolic"
            title = f"Volume · {percent}%"
        elif percent < 67:
            icon = "audio-volume-medium-symbolic"
            title = f"Volume · {percent}%"
        else:
            icon = "audio-volume-high-symbolic"
            title = f"Volume · {percent}%"
        self.window.push_peek(
            PeekEvent(
                key="volume",
                icon=icon,
                title=title,
                progress=min(1.0, max(0.0, percent / 100.0)),
                priority=85,
                duration=min(2.0, float(self.cfg.get("peek_seconds", 2.4))),
            )
        )

    def _on_brightness_change(self, percent: int) -> None:
        if self.window is None or not self.cfg.get("modules", {}).get("osd", True):
            return
        self.window.push_peek(
            PeekEvent(
                key="brightness",
                icon="display-brightness-symbolic",
                title=f"Brightness · {percent}%",
                progress=min(1.0, max(0.0, percent / 100.0)),
                priority=85,
                duration=min(2.0, float(self.cfg.get("peek_seconds", 2.4))),
            )
        )

    def _on_notification(self, app_name: str, summary: str, body: str) -> None:
        if (
            self.window is None
            or self.cfg.get("dnd", False)
            or not self.cfg.get("modules", {}).get("notifications", True)
        ):
            return
        self.window.set_recent_notification(summary, body or app_name)
        self.window.push_peek(
            PeekEvent(
                key="notify",
                icon="notifications-symbolic",
                title=summary,
                body=body or app_name,
                priority=60,
                duration=float(self.cfg.get("peek_seconds", 2.4)),
            )
        )

    def _push_custom_peek(self, title: str, body: str) -> None:
        if self.window is None:
            return
        self.window.set_recent_notification(title, body)
        self.window.push_peek(
            PeekEvent(
                key="notify",
                icon="notifications-symbolic",
                title=title,
                body=body,
                priority=60,
                duration=float(self.cfg.get("peek_seconds", 2.4)),
            )
        )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv if argv is None else argv
    if _has_version_flag(args[1:]):
        sys.stdout.write(f"{CLI_NAME} {__version__}\n")
        return 0
    if _has_help_flag(args[1:]):
        sys.stdout.write(_format_help())
        return 0

    probe = LostPileApp()
    registered = False
    try:
        registered = bool(probe.register(None))
    except GLib.Error:
        registered = False

    if registered and probe.get_is_remote():
        return probe.run(args)

    qt_app = QtGui.QGuiApplication([CLI_NAME])
    qt_app.setApplicationName(APP_NAME)
    qt_app.setApplicationVersion(__version__)
    qt_app.setDesktopFileName(APP_ID)
    qt_app.setQuitOnLastWindowClosed(False)

    probe._qt_app = qt_app
    if registered:
        probe.hold()
        probe._holding = True

    early = probe.apply_local_args(args[1:])
    if early >= 0:
        probe.shutdown_services()
        if probe._holding:
            probe.release()
            probe._holding = False
        return early

    try:
        return int(qt_app.exec())
    finally:
        probe.shutdown_services()
        if probe._holding:
            probe.release()
            probe._holding = False
