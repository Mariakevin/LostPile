"""Qt Quick controller bridge and state orchestration for LostPile."""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6 import QtCore, QtGui

from lostpile.core.peek_queue import PeekEvent, PeekQueue
from lostpile.core.state import IslandState
from lostpile.services.mpris import TrackState
from lostpile.ui.blur import BlurController
from lostpile.ui.fonts import ensure_fonts
from lostpile.ui.theme import build_theme_tokens

from pathlib import Path

_SHADER_DIR = Path(__file__).resolve().parent / "shaders"


def format_clock(clock_24h: bool = True, now: time.struct_time | None = None) -> str:
    """Format local wall-clock time for the pill and card."""
    current = now if now is not None else time.localtime()
    fmt = "%H:%M" if clock_24h else "%I:%M"
    return time.strftime(fmt, current)


def format_duration_us(micros: int | float) -> str:
    """Format MPRIS microsecond durations cleanly as ``M:SS`` or ``H:MM:SS``."""
    secs = max(0, int(micros // 1_000_000))
    mins, rem = divmod(secs, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{rem:02d}"
    return f"{mins}:{rem:02d}"


def resolve_layer_name(cfg: dict) -> str:
    """Return validated LayerShellQt layer name."""
    return "overlay" if cfg.get("layer") == "overlay" else "top"


def resolve_shape_name(cfg: dict) -> str:
    """Return validated island silhouette preset name."""
    shape = cfg.get("shape")
    return shape if shape in ("pill", "notch", "squircle", "slim") else "pill"


def select_screen(screens, connector: str):
    """Find matching QScreen by connector name or return None."""
    target = (connector or "").strip()
    if not target or not screens:
        return None
    for scr in screens:
        name = getattr(scr, "name", lambda: "")() if scr is not None else ""
        if name == target:
            return scr
    return None


def available_monitors(screens=None) -> list[str]:
    """List connected monitor connector names on the active Qt GUI application."""
    items = screens if screens is not None else QtGui.QGuiApplication.screens()
    out: list[str] = []
    for scr in items or ():
        name = getattr(scr, "name", lambda: "")() if scr is not None else ""
        if name:
            out.append(name)
    return out


def battery_color_for_state(
    percent: float, charging: bool, accent: str
) -> QtGui.QColor:
    """Return status QColor for pill and header battery progress rings."""
    if percent < 0:
        return QtGui.QColor(127, 166, 184, 255)
    if charging:
        return QtGui.QColor(accent)
    if percent < 20.0:
        return QtGui.QColor(192, 69, 47, 255)
    return QtGui.QColor(110, 154, 99, 255)


class IslandController(QtCore.QObject):
    """Reactive QObject bridge connecting Python D-Bus services to Qt Quick QML."""

    modeChanged = QtCore.Signal()
    configChanged = QtCore.Signal()
    themeChanged = QtCore.Signal()
    timeChanged = QtCore.Signal()
    mediaChanged = QtCore.Signal()
    positionChanged = QtCore.Signal()
    batteryChanged = QtCore.Signal()
    eyesChanged = QtCore.Signal()
    peekChanged = QtCore.Signal()
    notifChanged = QtCore.Signal()
    settingsChanged = QtCore.Signal()

    def __init__(
        self,
        cfg: dict,
        on_toggle_dnd: Callable[[], None] | None = None,
        on_open_settings: Callable[[], None] | None = None,
        on_media_action: Callable[[str], None] | None = None,
        on_query_position: Callable[[Callable[[int], None]], None] | None = None,
        on_seek: Callable[[str, int, int], None] | None = None,
        on_eyes_active: Callable[[bool], None] | None = None,
    ):
        super().__init__()
        self.cfg = cfg
        self.state = IslandState("pill")
        self._peek_queue = PeekQueue()
        self._active_peek: PeekEvent | None = None
        self._on_toggle_dnd = on_toggle_dnd
        self._on_open_settings = on_open_settings
        self._on_media_action = on_media_action
        self._on_query_position = on_query_position
        self._on_seek = on_seek
        self._on_eyes_active = on_eyes_active

        self._blur = BlurController()
        self._resolved_accent = str(cfg.get("accent", "#ff9f0a"))
        self._tokens = build_theme_tokens(cfg, resolved_accent=self._resolved_accent)
        self._font_display, self._font_mono = ensure_fonts()
        self._settings_open = False
        self._visible = False
        self._global_cursor_active = False

        # Media state
        self._track: TrackState | None = None
        self._pos_us = 0
        self._seek_grace_until = 0.0
        self._pending_seek: tuple[str, int, int] | None = None

        # Battery state
        self._batt: tuple[float, bool] = (-1.0, False)

        # Mascot eyes state
        self._gx = 0.0
        self._gy = 0.0
        self._sleeping = False
        self._eyes_active = False

        # Latest notification state
        self._notif_title = ""
        self._notif_body = ""

        # Wall clock strings
        self._clock_text = ""
        self._date_text = ""
        self._weekday_text = ""

        # Timers managed safely on Qt event loop
        self._peek_timer = QtCore.QTimer(self)
        self._peek_timer.setSingleShot(True)
        self._peek_timer.timeout.connect(self._on_peek_timeout)

        self._pos_timer = QtCore.QTimer(self)
        self._pos_timer.setInterval(1000)
        self._pos_timer.timeout.connect(self._poll_position)

        self._seek_timer = QtCore.QTimer(self)
        self._seek_timer.setSingleShot(True)
        self._seek_timer.setInterval(110)
        self._seek_timer.timeout.connect(self._flush_seek)

        self._clock_timer = QtCore.QTimer(self)
        self._clock_timer.setSingleShot(True)
        self._clock_timer.timeout.connect(self._on_clock_tick)

        self._sleep_timer = QtCore.QTimer(self)
        self._sleep_timer.setSingleShot(True)
        self._sleep_timer.setInterval(8000)
        self._sleep_timer.timeout.connect(self._enter_sleep)

        self._unsub_state = self.state.subscribe(self._on_mode_changed)
        self._update_clock_strings()
        self._arm_clock_timer()

    def attach_window(self, window: QtGui.QWindow | None) -> None:
        self._blur.attach(window)

    def shutdown(self) -> None:
        for timer in (
            self._peek_timer,
            self._pos_timer,
            self._seek_timer,
            self._clock_timer,
            self._sleep_timer,
        ):
            timer.stop()
        self._unsub_state()
        self._blur.attach(None)

    # -- Mode & Peek API ----------------------------------------------------

    @QtCore.Slot()
    def expand(self) -> None:
        self._peek_timer.stop()
        self._peek_queue.clear()
        self._active_peek = None
        self.peekChanged.emit()
        self.state.expand()

    @QtCore.Slot()
    def collapse(self) -> None:
        self._peek_timer.stop()
        self._active_peek = None
        self.peekChanged.emit()
        self.state.collapse()

    @QtCore.Slot(result=str)
    def toggle(self) -> str:
        if self.state.mode == "expanded":
            self.collapse()
        else:
            self.expand()
        return self.state.mode

    @QtCore.Slot()
    @QtCore.Slot(bool)
    def dismissPeek(self, clear_queue: bool = False) -> None:
        self._peek_timer.stop()
        if clear_queue:
            self._peek_queue.clear()
        nxt = self._peek_queue.pop_next()
        if nxt is not None and self.state.mode != "expanded":
            self._display_peek(nxt)
            return
        self._active_peek = None
        self.peekChanged.emit()
        self.state.collapse()

    def push_peek(self, event: PeekEvent) -> None:
        """Display or enqueue a transient peek without interrupting expanded use."""
        if self.state.mode == "expanded":
            return
        if (
            self.state.mode == "peek"
            and self._active_peek is not None
            and self._active_peek.key == event.key
        ):
            self._display_peek(event)
            return
        if (
            self.state.mode == "peek"
            and self._active_peek is not None
            and event.priority > self._active_peek.priority
        ):
            self._peek_queue.push(self._active_peek)
            self._display_peek(event)
            return
        if self.state.mode == "pill":
            self._display_peek(event)
            return
        self._peek_queue.push(event)

    def _display_peek(self, event: PeekEvent) -> None:
        self._active_peek = event
        self.peekChanged.emit()
        self.state.show_peek()
        ms = max(600, round(float(event.duration) * 1000))
        self._peek_timer.start(ms)

    def _on_peek_timeout(self) -> None:
        self.dismissPeek(False)

    def _on_mode_changed(self, _mode: str) -> None:
        self.modeChanged.emit()
        self._sync_pos_timer()
        self._sync_eyes_state()

    # -- Service & App Updates ----------------------------------------------

    def apply_config(self, cfg: dict) -> None:
        self.cfg = cfg
        if not cfg.get("modules", {}).get("media", True):
            self._track = None
            self._pos_us = 0
            self._seek_timer.stop()
            self._pending_seek = None
            self._seek_grace_until = 0.0
            self.mediaChanged.emit()
            self.positionChanged.emit()
        if not cfg.get("modules", {}).get("notifications", True):
            if self._notif_title or self._notif_body:
                self._notif_title = ""
                self._notif_body = ""
                self.notifChanged.emit()
        self._tokens = build_theme_tokens(cfg, resolved_accent=self._resolved_accent)
        self._update_clock_strings()
        self.configChanged.emit()
        self.themeChanged.emit()
        self.batteryChanged.emit()
        self._sync_pos_timer()
        self._sync_eyes_state()

    def set_accent(self, accent: str) -> None:
        self._resolved_accent = accent
        self._tokens = build_theme_tokens(self.cfg, resolved_accent=accent)
        self.themeChanged.emit()
        self.batteryChanged.emit()
        self.eyesChanged.emit()

    def set_settings_open(self, opened: bool) -> None:
        val = bool(opened)
        if val != self._settings_open:
            self._settings_open = val
            self.settingsChanged.emit()

    @staticmethod
    def _track_key(track: TrackState | None):
        if track is None:
            return None
        return (track.bus_name, track.track_id, track.title, track.length_us)

    def set_track(self, track: TrackState | None) -> None:
        if self._track_key(track) != self._track_key(self._track):
            self._pos_us = 0
            self._seek_timer.stop()
            self._pending_seek = None
            self._seek_grace_until = 0.0
        self._track = track
        self.mediaChanged.emit()
        self.positionChanged.emit()
        self._sync_pos_timer()
        self._sync_eyes_state()
        if track is not None and self.state.mode == "expanded" and track.length_us > 0:
            self._poll_position()

    def set_battery(self, percent: float, charging: bool) -> None:
        self._batt = (float(percent), bool(charging))
        self.batteryChanged.emit()

    def set_recent_notification(self, title: str, body: str) -> None:
        if not title and not body:
            return
        self._notif_title = str(title)
        self._notif_body = str(body)
        self.notifChanged.emit()

    def set_global_cursor_active(self, active: bool) -> None:
        self._global_cursor_active = bool(active)

    def set_global_cursor(self, nx: float, ny: float) -> None:
        if self.state.mode == "pill":
            self._move_eyes(nx, ny)

    # -- QML Interactive Slots ----------------------------------------------

    @QtCore.Slot()
    def toggleDnd(self) -> None:
        if self._on_toggle_dnd is not None:
            self._on_toggle_dnd()

    @QtCore.Slot()
    def toggleSettings(self) -> None:
        if self._on_open_settings is not None:
            self._on_open_settings()

    @QtCore.Slot(str)
    def mediaAction(self, action: str) -> None:
        if self._on_media_action is not None:
            self._on_media_action(action)

    @QtCore.Slot(float)
    def scrubTo(self, target_us: float) -> None:
        if self._track is None or self._on_seek is None:
            return
        if self._track.length_us <= 0 or not self._track.can_seek:
            return
        clamped = max(0, min(self._track.length_us, round(target_us)))
        base_us = (
            self._pending_seek[2] if self._pending_seek is not None else self._pos_us
        )
        self._pos_us = clamped
        self._seek_grace_until = time.monotonic() + 1.5
        self._pending_seek = (self._track.track_id, clamped, base_us)
        self.positionChanged.emit()
        self._seek_timer.start()

    @QtCore.Slot()
    def clearNotification(self) -> None:
        if self._notif_title or self._notif_body:
            self._notif_title = ""
            self._notif_body = ""
            self.notifChanged.emit()

    @QtCore.Slot(float, float)
    def onPointerMotion(self, nx: float, ny: float) -> None:
        if self.state.mode == "pill" and not self._global_cursor_active:
            self._move_eyes(nx, ny)

    @QtCore.Slot()
    def onPointerLeave(self) -> None:
        if self.state.mode == "pill" and not self._global_cursor_active:
            self._move_eyes(0.0, 0.0)

    @QtCore.Slot(bool)
    def onVisibilityChanged(self, visible: bool) -> None:
        self._visible = bool(visible)
        self._sync_pos_timer()
        self._sync_eyes_state()

    @QtCore.Slot(float, float, float, float, float, float)
    def syncBlurRegion(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        top_radius: float,
        bottom_radius: float,
    ) -> None:
        self._blur.update(x, y, w, h, top_radius, bottom_radius, enabled=True)

    # -- Internal Helpers ---------------------------------------------------

    def _move_eyes(self, nx: float, ny: float) -> None:
        gx = max(-1.0, min(1.0, float(nx)))
        gy = max(-1.0, min(1.0, float(ny)))
        if abs(gx - self._gx) <= 0.002 and abs(gy - self._gy) <= 0.002:
            return
        self._gx = gx
        self._gy = gy
        self._sleeping = False
        self.eyesChanged.emit()
        if self._eyes_active:
            self._sleep_timer.start()

    def _enter_sleep(self) -> None:
        if self._eyes_active and not self._sleeping:
            self._sleeping = True
            self.eyesChanged.emit()

    def _sync_eyes_state(self) -> None:
        active = bool(
            self._visible
            and self.state.mode == "pill"
            and self._active_track() is None
            and self.cfg.get("modules", {}).get("eyes", True)
        )
        if active != self._eyes_active:
            self._eyes_active = active
            if active:
                self._sleeping = False
                self._sleep_timer.start()
            else:
                self._sleep_timer.stop()
                self._sleeping = False
            self.eyesChanged.emit()
            if self._on_eyes_active is not None:
                self._on_eyes_active(active)

    def _sync_pos_timer(self) -> None:
        track = self._active_track()
        want = bool(
            self._visible
            and self.state.mode == "expanded"
            and track is not None
            and track.playing
            and track.length_us > 0
            and self._on_query_position is not None
        )
        if want and not self._pos_timer.isActive():
            self._pos_timer.start()
            self._poll_position()
        elif not want and self._pos_timer.isActive():
            self._pos_timer.stop()

    def _poll_position(self) -> None:
        if self._track is None or self._on_query_position is None:
            self._pos_timer.stop()
            return
        self._on_query_position(self._on_pos_result)

    def _on_pos_result(self, pos_us: int) -> None:
        if self._track is None or self._track.length_us <= 0:
            return
        if self._pending_seek is not None or time.monotonic() < self._seek_grace_until:
            return
        self._pos_us = min(self._track.length_us, max(0, pos_us))
        self.positionChanged.emit()

    def _flush_seek(self) -> None:
        pending = self._pending_seek
        self._pending_seek = None
        if (
            pending is not None
            and self._on_seek is not None
            and self._track is not None
        ):
            self._on_seek(*pending)

    def _update_clock_strings(self) -> None:
        now = time.localtime()
        self._clock_text = format_clock(bool(self.cfg.get("clock_24h", True)), now=now)
        self._date_text = time.strftime("%a, %b %d", now)
        self._weekday_text = time.strftime("%A, %b %d", now)

    def _arm_clock_timer(self) -> None:
        delay_ms = max(1000, (60 - time.localtime().tm_sec) * 1000)
        self._clock_timer.start(delay_ms)

    def _on_clock_tick(self) -> None:
        self._update_clock_strings()
        self.timeChanged.emit()
        self._arm_clock_timer()

    def _active_track(self) -> TrackState | None:
        if not self.cfg.get("modules", {}).get("media", True):
            return None
        return self._track

    # -- Qt Properties for QML Binding --------------------------------------

    @QtCore.Property(str, notify=modeChanged)
    def mode(self) -> str:
        return self.state.mode

    @QtCore.Property(str, notify=configChanged)
    def layer(self) -> str:
        return resolve_layer_name(self.cfg)

    @QtCore.Property(str, notify=configChanged)
    def shape(self) -> str:
        return resolve_shape_name(self.cfg)

    @QtCore.Property(int, notify=configChanged)
    def marginTop(self) -> int:
        if resolve_shape_name(self.cfg) == "notch":
            return 0
        return int(self.cfg.get("margin_top", 0))

    @QtCore.Property(bool, notify=configChanged)
    def overlapPanel(self) -> bool:
        return bool(self.cfg.get("overlap_panel", True))

    @QtCore.Property(str, notify=configChanged)
    def monitorName(self) -> str:
        return str(self.cfg.get("monitor", ""))

    @QtCore.Property(bool, notify=configChanged)
    def dnd(self) -> bool:
        return bool(self.cfg.get("dnd", False))

    @QtCore.Property(bool, notify=configChanged)
    def eyesEnabled(self) -> bool:
        return bool(self.cfg.get("modules", {}).get("eyes", True))

    @QtCore.Property(bool, notify=settingsChanged)
    def settingsOpen(self) -> bool:
        return self._settings_open

    # Theme properties
    @QtCore.Property(str, notify=themeChanged)
    def accentColor(self) -> str:
        return self._tokens.accent

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def accentQColor(self) -> QtGui.QColor:
        c = QtGui.QColor(self._tokens.accent)
        return c

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def topColor(self) -> QtGui.QColor:
        return self._tokens.top_color

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def bottomColor(self) -> QtGui.QColor:
        return self._tokens.bottom_color

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def borderColor(self) -> QtGui.QColor:
        return self._tokens.border_color

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def cardBgColor(self) -> QtGui.QColor:
        return self._tokens.card_bg

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def cardHiColor(self) -> QtGui.QColor:
        return self._tokens.card_hi

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def inkColor(self) -> QtGui.QColor:
        return self._tokens.ink

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def mutedColor(self) -> QtGui.QColor:
        return self._tokens.muted

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def ruleColor(self) -> QtGui.QColor:
        return self._tokens.rule

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def ruleStrongColor(self) -> QtGui.QColor:
        return self._tokens.rule_strong

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def slipLoColor(self) -> QtGui.QColor:
        return self._tokens.slip_lo

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def paperColor(self) -> QtGui.QColor:
        return self._tokens.paper

    @QtCore.Property(QtGui.QColor, notify=themeChanged)
    def shadowColor(self) -> QtGui.QColor:
        return self._tokens.shadow

    # Type properties
    @QtCore.Property(str, constant=True)
    def fontDisplay(self) -> str:
        return self._font_display

    @QtCore.Property(str, constant=True)
    def fontMono(self) -> str:
        return self._font_mono

    # Shader asset paths
    @QtCore.Property(str, constant=True)
    def vertShaderUrl(self) -> str:
        return QtCore.QUrl.fromLocalFile(
            str(_SHADER_DIR / "glass_shell.vert.qsb")
        ).toString()

    @QtCore.Property(str, constant=True)
    def fragShaderUrl(self) -> str:
        return QtCore.QUrl.fromLocalFile(
            str(_SHADER_DIR / "glass_shell.frag.qsb")
        ).toString()

    # Clock properties
    @QtCore.Property(str, notify=timeChanged)
    def clockText(self) -> str:
        return self._clock_text

    @QtCore.Property(str, notify=timeChanged)
    def dateText(self) -> str:
        return self._date_text

    @QtCore.Property(str, notify=timeChanged)
    def weekdayDateText(self) -> str:
        return self._weekday_text

    # Media properties
    @QtCore.Property(bool, notify=mediaChanged)
    def hasTrack(self) -> bool:
        return self._active_track() is not None

    @QtCore.Property(str, notify=mediaChanged)
    def trackTitle(self) -> str:
        t = self._active_track()
        return (t.title or "Playing") if t is not None else ""

    @QtCore.Property(str, notify=mediaChanged)
    def trackSubtitle(self) -> str:
        t = self._active_track()
        if t is None:
            return ""
        sub = " · ".join(p for p in (t.artist, t.album) if p)
        return sub or "Media Player"

    @QtCore.Property(str, notify=mediaChanged)
    def artUrl(self) -> str:
        t = self._active_track()
        if t is None or not t.art_path:
            return ""
        return QtCore.QUrl.fromLocalFile(t.art_path).toString()

    @QtCore.Property(bool, notify=mediaChanged)
    def trackPlaying(self) -> bool:
        t = self._active_track()
        return bool(t.playing) if t is not None else False

    @QtCore.Property(bool, notify=mediaChanged)
    def canNext(self) -> bool:
        t = self._active_track()
        return bool(t.can_next) if t is not None else False

    @QtCore.Property(bool, notify=mediaChanged)
    def canPrev(self) -> bool:
        t = self._active_track()
        return bool(t.can_prev) if t is not None else False

    @QtCore.Property(bool, notify=mediaChanged)
    def canSeek(self) -> bool:
        t = self._active_track()
        return bool(t.can_seek) if t is not None else False

    @QtCore.Property(float, notify=mediaChanged)
    def lengthUs(self) -> float:
        t = self._active_track()
        return float(max(0, t.length_us)) if t is not None else 0.0

    @QtCore.Property(float, notify=positionChanged)
    def positionUs(self) -> float:
        return float(max(0, self._pos_us))

    @QtCore.Property(str, notify=positionChanged)
    def positionText(self) -> str:
        return format_duration_us(self._pos_us)

    @QtCore.Property(str, notify=mediaChanged)
    def durationText(self) -> str:
        t = self._active_track()
        return format_duration_us(t.length_us) if t is not None else "0:00"

    # Battery properties
    @QtCore.Property(bool, notify=batteryChanged)
    def cardShowBattery(self) -> bool:
        return bool(self.cfg.get("modules", {}).get("battery", True))

    @QtCore.Property(bool, notify=batteryChanged)
    def pillShowBattery(self) -> bool:
        return (
            bool(self.cfg.get("modules", {}).get("battery", True))
            and self._batt[0] >= 0
        )

    @QtCore.Property(float, notify=batteryChanged)
    def batteryFraction(self) -> float:
        pct, _ = self._batt
        return 1.0 if pct < 0 else max(0.0, min(1.0, pct / 100.0))

    @QtCore.Property(bool, notify=batteryChanged)
    def batteryCharging(self) -> bool:
        return bool(self._batt[1])

    @QtCore.Property(str, notify=batteryChanged)
    def batteryText(self) -> str:
        pct, _ = self._batt
        return "AC" if pct < 0 else f"{pct:.0f}%"

    @QtCore.Property(str, notify=batteryChanged)
    def batteryTooltip(self) -> str:
        pct, charging = self._batt
        if pct < 0:
            return "AC Power"
        return f"{pct:.0f}% · {'Charging' if charging else 'Battery'}"

    @QtCore.Property(QtGui.QColor, notify=batteryChanged)
    def batteryColor(self) -> QtGui.QColor:
        return battery_color_for_state(
            self._batt[0], self._batt[1], self._tokens.accent
        )

    # Eyes properties
    @QtCore.Property(float, notify=eyesChanged)
    def eyesGazeX(self) -> float:
        return self._gx

    @QtCore.Property(float, notify=eyesChanged)
    def eyesGazeY(self) -> float:
        return self._gy

    @QtCore.Property(bool, notify=eyesChanged)
    def eyesSleeping(self) -> bool:
        return self._sleeping

    # Peek properties
    @QtCore.Property(str, notify=peekChanged)
    def peekIconName(self) -> str:
        return (
            self._active_peek.icon or "dialog-information-symbolic"
            if self._active_peek
            else ""
        )

    @QtCore.Property(str, notify=peekChanged)
    def peekTitle(self) -> str:
        return self._active_peek.title if self._active_peek else ""

    @QtCore.Property(str, notify=peekChanged)
    def peekBody(self) -> str:
        return self._active_peek.body.strip() if self._active_peek else ""

    @QtCore.Property(bool, notify=peekChanged)
    def hasPeekProgress(self) -> bool:
        return self._active_peek is not None and self._active_peek.progress is not None

    @QtCore.Property(float, notify=peekChanged)
    def peekProgress(self) -> float:
        if self._active_peek is None or self._active_peek.progress is None:
            return 0.0
        return max(0.0, min(1.0, float(self._active_peek.progress)))

    # Notification strip properties
    @QtCore.Property(bool, notify=notifChanged)
    def hasNotif(self) -> bool:
        return bool(self._notif_title or self._notif_body)

    @QtCore.Property(str, notify=notifChanged)
    def notifTitle(self) -> str:
        return self._notif_title

    @QtCore.Property(str, notify=notifChanged)
    def notifBody(self) -> str:
        return self._notif_body
