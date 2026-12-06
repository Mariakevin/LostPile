"""Global cursor coordinate tracker for expressive MascotEyes outside the pill."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import threading
from typing import ClassVar

from gi.repository import Gio, GLib, GObject

from ledgepill.services.desktop_backends import (
    _KdeScriptBridge,
    _run_json,
    detect_wm_backend,
)

_CURSOR_IFACE_XML = """
<node>
  <interface name="it.zorn.LedgePill.Cursor">
    <method name="Move">
      <arg type="s" name="pos" direction="in"/>
    </method>
  </interface>
</node>
"""
_CURSOR_DBUS_PATH = "/it/zorn/LedgePill/Cursor"
_CURSOR_DBUS_IFACE = "it.zorn.LedgePill.Cursor"
_KWIN_CURSOR_SCRIPT = "ledgepill-cursor"


class CursorWatcher(GObject.Object):
    """Global cursor coordinate tracker for expressive MascotEyes outside the pill."""

    __gsignals__: ClassVar[dict] = {
        "moved": (GObject.SignalFlags.RUN_FIRST, None, (float, float)),
        "active-changed": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
    }

    def __init__(self, backend: str | None = None):
        super().__init__()
        self._backend = backend or self.detect_backend()
        self._active = False
        self.global_active = False
        self._gen = 0
        self._last_pos: tuple[float, float] | None = None
        self._timer = 0
        self._poll_busy = False
        self._bus: Gio.DBusConnection | None = None
        self._kde_bridge: _KdeScriptBridge | None = None
        self._x11 = None
        self._x11_dpy = None
        self._x11_root = 0
        self._xdotool = shutil.which("xdotool") or ""

    @staticmethod
    def detect_backend() -> str:
        wm = detect_wm_backend()
        if wm != "none":
            return wm
        if os.environ.get("DISPLAY"):
            return "x11"
        return "none"

    @staticmethod
    def parse_pair(raw: str) -> tuple[float, float] | None:
        parts = [p.strip() for p in (raw or "").split(",")]
        if len(parts) != 2:
            return None
        try:
            return float(parts[0]), float(parts[1])
        except ValueError:
            return None

    @staticmethod
    def parse_hypr_cursor(raw: str) -> tuple[float, float] | None:
        text = (raw or "").strip()
        if not text:
            return None
        if text.startswith("{"):
            try:
                data = json.loads(text)
                if isinstance(data, dict) and "x" in data and "y" in data:
                    return float(data["x"]), float(data["y"])
            except (ValueError, TypeError):
                return None
        return CursorWatcher.parse_pair(text)

    @staticmethod
    def parse_sway_cursor(raw: object) -> tuple[float, float] | None:
        data = raw
        if isinstance(raw, str):
            try:
                data = json.loads(raw)
            except ValueError:
                return None
        if not isinstance(data, list):
            return None
        for seat in data:
            if not isinstance(seat, dict):
                continue
            cur = seat.get("cursor")
            if isinstance(cur, dict) and "x" in cur and "y" in cur:
                try:
                    return float(cur["x"]), float(cur["y"])
                except (ValueError, TypeError):
                    continue
        return None

    @staticmethod
    def parse_xdotool_shell(raw: str) -> tuple[float, float] | None:
        vals: dict[str, float] = {}
        for line in (raw or "").splitlines():
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip().upper()
            if k in ("X", "Y"):
                try:
                    vals[k] = float(v.strip())
                except ValueError:
                    return None
        if "X" in vals and "Y" in vals:
            return vals["X"], vals["Y"]
        return None

    @staticmethod
    def normalize_cursor(
        gx: float,
        gy: float,
        mon_x: float,
        mon_y: float,
        mon_w: float,
        mon_h: float,
        margin_top: int = 0,
    ) -> tuple[float, float]:
        cx = float(mon_x) + float(mon_w) / 2.0
        cy = float(mon_y) + float(margin_top) + 18.0
        dx = max(240.0, float(mon_w) * 0.42)
        nx = max(-1.0, min(1.0, (float(gx) - cx) / dx))
        if gy < cy:
            dy_up = max(18.0, float(margin_top) + 24.0)
            ny = max(-1.0, (float(gy) - cy) / dy_up)
        else:
            dy_down = max(240.0, (float(mon_h) - float(margin_top)) * 0.65)
            ny = min(1.0, (float(gy) - cy) / dy_down)
        return nx, ny

    def start(self):
        if self._active or self._backend == "none":
            return
        self._active = True
        self._gen += 1
        gen = self._gen
        self._last_pos = None
        if self._backend == "kde":
            self._start_kde(gen)
        elif self._backend in ("hyprland", "sway"):
            self._set_global_active(True)
            self._timer = GLib.timeout_add(45, self._poll_tick)
        elif self._backend == "x11":
            if self._init_x11():
                self._set_global_active(True)
                self._timer = GLib.timeout_add(45, self._x11_tick)
            elif self._xdotool:
                self._set_global_active(True)
                self._timer = GLib.timeout_add(65, self._poll_tick)
            else:
                self._active = False

    def stop(self):
        self._active = False
        self._gen += 1
        self._poll_busy = False
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        self._cleanup_kde()
        self._cleanup_x11()
        self._set_global_active(False)

    def _set_global_active(self, active: bool):
        if active != self.global_active:
            self.global_active = active
            self.emit("active-changed", active)

    def _emit_if_changed(self, x: float, y: float):
        if not self._active:
            return
        if (
            self._last_pos is not None
            and abs(x - self._last_pos[0]) < 1.5
            and abs(y - self._last_pos[1]) < 1.5
        ):
            return
        self._last_pos = (x, y)
        self.emit("moved", x, y)

    # -- KDE Plasma KWin scripting D-Bus cursor push ------------------------

    @staticmethod
    def _build_cursor_js(unique: str) -> str:
        return (
            "(function () {\n"
            f"    var SVC = {json.dumps(unique)};\n"
            f"    var PATH = {json.dumps(_CURSOR_DBUS_PATH)};\n"
            f"    var IFACE = {json.dumps(_CURSOR_DBUS_IFACE)};\n"
            "    var lastTs = 0;\n"
            "    var lastX = -999999;\n"
            "    var lastY = -999999;\n"
            "    function sendPos() {\n"
            '        if (typeof workspace === "undefined") { return; }\n'
            "        var p = workspace.cursorPos;\n"
            "        if (!p) { return; }\n"
            "        var x = Math.round(p.x);\n"
            "        var y = Math.round(p.y);\n"
            "        var now = Date.now();\n"
            "        if (now - lastTs < 25) { return; }\n"
            "        if (Math.abs(x - lastX) < 3 && Math.abs(y - lastY) < 3) { return; }\n"
            "        lastTs = now;\n"
            "        lastX = x;\n"
            "        lastY = y;\n"
            '        callDBus(SVC, PATH, IFACE, "Move", String(x) + "," + String(y));\n'
            "    }\n"
            "    if (\n"
            '        typeof workspace !== "undefined" &&\n'
            "        workspace.cursorPosChanged &&\n"
            '        typeof workspace.cursorPosChanged.connect === "function"\n'
            "    ) {\n"
            "        workspace.cursorPosChanged.connect(sendPos);\n"
            "    }\n"
            "    sendPos();\n"
            "})();\n"
        )

    def _start_kde(self, gen: int):
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self._bus = None
            self._active = False
            return
        self._kde_bridge = _KdeScriptBridge(
            dbus_path=_CURSOR_DBUS_PATH,
            iface_xml=_CURSOR_IFACE_XML,
            method_name="Move",
            script_name=_KWIN_CURSOR_SCRIPT,
            js_builder=self._build_cursor_js,
            on_call=lambda raw: (
                (parsed := self.parse_pair(str(raw or "")))
                and self._emit_if_changed(*parsed)
            ),
            on_ready=lambda: (
                self._active and gen == self._gen and self._set_global_active(True)
            ),
        )
        if not self._kde_bridge.start(self._bus):
            self._kde_bridge = None
            self._active = False

    def _cleanup_kde(self):
        if self._kde_bridge is not None:
            self._kde_bridge.stop()
            self._kde_bridge = None

    # -- Hyprland / Sway / xdotool poll worker ------------------------------

    def _poll_tick(self) -> bool:
        if not self._active:
            return False
        if not self._poll_busy:
            self._poll_busy = True
            threading.Thread(
                target=self._poll_cursor_worker, args=(self._gen,), daemon=True
            ).start()
        return True

    def _poll_cursor_worker(self, gen: int):
        pos: tuple[float, float] | None = None
        try:
            if self._backend == "hyprland":
                out = subprocess.run(
                    ["hyprctl", "cursorpos", "-j"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=0.5,
                )
                if out.returncode == 0:
                    pos = self.parse_hypr_cursor(out.stdout)
            elif self._backend == "sway":
                data = _run_json(["swaymsg", "-t", "get_seats"])
                pos = self.parse_sway_cursor(data)
            elif self._backend == "x11" and self._xdotool:
                out = subprocess.run(
                    [self._xdotool, "getmouselocation", "--shell"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=0.5,
                )
                if out.returncode == 0:
                    pos = self.parse_xdotool_shell(out.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            pos = None
        finally:
            GLib.idle_add(self._apply_poll_pos, pos, gen)

    def _apply_poll_pos(self, pos: tuple[float, float] | None, gen: int) -> bool:
        self._poll_busy = False
        if self._active and gen == self._gen and pos is not None:
            self._emit_if_changed(*pos)
        return False

    # -- X11 libX11 fast query ---------------------------------------------

    def _init_x11(self) -> bool:
        try:
            x11 = ctypes.CDLL("libX11.so.6")
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            x11.XDefaultRootWindow.restype = ctypes.c_ulong
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
            x11.XCloseDisplay.restype = ctypes.c_int
            x11.XQueryPointer.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_uint),
            ]
            x11.XQueryPointer.restype = ctypes.c_int
            dpy = x11.XOpenDisplay(None)
            if not dpy:
                return False
            self._x11 = x11
            self._x11_dpy = dpy
            self._x11_root = x11.XDefaultRootWindow(dpy)
            return True
        except OSError:
            self._x11 = None
            self._x11_dpy = None
            return False

    def _x11_tick(self) -> bool:
        if not self._active or self._x11 is None or not self._x11_dpy:
            return False
        root_r = ctypes.c_ulong()
        child_r = ctypes.c_ulong()
        rx = ctypes.c_int()
        ry = ctypes.c_int()
        wx = ctypes.c_int()
        wy = ctypes.c_int()
        mask = ctypes.c_uint()
        ok = self._x11.XQueryPointer(
            self._x11_dpy,
            self._x11_root,
            ctypes.byref(root_r),
            ctypes.byref(child_r),
            ctypes.byref(rx),
            ctypes.byref(ry),
            ctypes.byref(wx),
            ctypes.byref(wy),
            ctypes.byref(mask),
        )
        if ok:
            self._emit_if_changed(float(rx.value), float(ry.value))
        return True

    def _cleanup_x11(self):
        if self._x11 is not None and self._x11_dpy:
            try:
                self._x11.XCloseDisplay(self._x11_dpy)
            except (OSError, ctypes.ArgumentError):
                pass
        self._x11_dpy = None
        self._x11 = None
