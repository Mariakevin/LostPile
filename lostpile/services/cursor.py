"""Global Linux cursor coordinate service for LostPile mascot eyes."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Callable

from gi.repository import Gio, GLib

_CURSOR_IFACE_XML = """
<node>
  <interface name="io.github.lostpile.LostPile.Cursor">
    <method name="Move">
      <arg type="s" name="pos" direction="in"/>
    </method>
  </interface>
</node>
"""
_CURSOR_DBUS_PATH = "/io/github/lostpile/LostPile/Cursor"
_CURSOR_DBUS_IFACE = "io.github.lostpile.LostPile.Cursor"
_KWIN_CURSOR_SCRIPT = "lostpile-cursor"


def detect_cursor_backend() -> str:
    """Detect the active Linux compositor / display server backend for cursor queries."""
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        return "hyprland"
    if os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
        return "sway"
    if (
        os.environ.get("KDE_FULL_SESSION")
        or "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    ):
        return "kde"
    if os.environ.get("DISPLAY"):
        return "x11"
    return "none"


def parse_pair(raw: str) -> tuple[float, float] | None:
    parts = [p.strip() for p in (raw or "").split(",")]
    if len(parts) != 2:
        return None
    try:
        return float(parts[0]), float(parts[1])
    except ValueError:
        return None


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
    return parse_pair(text)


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


def normalize_cursor(
    gx: float,
    gy: float,
    mon_x: float,
    mon_y: float,
    mon_w: float,
    mon_h: float,
    margin_top: int = 0,
) -> tuple[float, float]:
    """Map global screen coordinates to normalized gaze vector ``(-1..1, -1..1)``."""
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


class _KdeCursorBridge:
    """Minimal KWin Plasma 5/6 script bridge pushing cursorPosChanged over D-Bus."""

    def __init__(self, on_pos: Callable[[str], None], on_ready: Callable[[], None]):
        self._on_pos = on_pos
        self._on_ready = on_ready
        self._bus: Gio.DBusConnection | None = None
        self._reg_id = 0
        self._loaded = False
        self._js_path = ""
        self._active = False
        self._gen = 0

    @staticmethod
    def build_js(unique_name: str) -> str:
        return (
            "(function () {\n"
            f"    var SVC = {json.dumps(unique_name)};\n"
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
            "        if (Math.abs(x - lastX) < 2 && Math.abs(y - lastY) < 2) { return; }\n"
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

    def start(self, bus: Gio.DBusConnection) -> bool:
        if self._reg_id or self._active:
            self.stop()
        self._bus = bus
        unique = bus.get_unique_name()
        if not unique:
            return False
        self._gen += 1
        gen = self._gen
        try:
            node = Gio.DBusNodeInfo.new_for_xml(_CURSOR_IFACE_XML)
            self._reg_id = bus.register_object(
                _CURSOR_DBUS_PATH,
                node.interfaces[0],
                self._handle_call,
                None,
                None,
            )
        except GLib.Error:
            self._reg_id = 0
            return False

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                prefix=f"{_KWIN_CURSOR_SCRIPT}-",
                suffix=".js",
                encoding="utf-8",
                delete=False,
            ) as tmp:
                tmp.write(self.build_js(unique))
                js_path = tmp.name
        except OSError:
            self.stop()
            return False

        self._active = True
        self._js_path = js_path
        bus.call(
            "org.kde.KWin",
            "/Scripting",
            "org.kde.kwin.Scripting",
            "unloadScript",
            GLib.Variant("(s)", (_KWIN_CURSOR_SCRIPT,)),
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda b, r: self._on_unloaded(b, r, js_path, gen),
        )
        return True

    def _on_unloaded(self, bus, res, js_path: str, gen: int) -> None:
        try:
            bus.call_finish(res)
        except GLib.Error:
            pass
        if not self._active or gen != self._gen or self._bus is None:
            self._remove_file(js_path)
            return
        self._bus.call(
            "org.kde.KWin",
            "/Scripting",
            "org.kde.kwin.Scripting",
            "loadScript",
            GLib.Variant("(ss)", (js_path, _KWIN_CURSOR_SCRIPT)),
            GLib.VariantType("(i)"),
            Gio.DBusCallFlags.NONE,
            1500,
            None,
            lambda b, r: self._on_loaded(b, r, js_path, gen),
        )

    def _on_loaded(self, bus, res, js_path: str, gen: int) -> None:
        try:
            script_id = int(bus.call_finish(res).unpack()[0])
        except (GLib.Error, TypeError, ValueError):
            self._remove_file(js_path)
            return
        if script_id < 0 or not self._active or gen != self._gen or self._bus is None:
            self._remove_file(js_path)
            return
        self._loaded = True
        self._run(script_id, f"/{script_id}", js_path, gen, fallback=True)

    def _run(
        self, script_id: int, obj_path: str, js_path: str, gen: int, fallback: bool
    ) -> None:
        if self._bus is None:
            self._remove_file(js_path)
            return
        self._bus.call(
            "org.kde.KWin",
            obj_path,
            "org.kde.kwin.Script",
            "run",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda b, r: self._on_ran(b, r, script_id, js_path, gen, fallback),
        )

    def _on_ran(
        self, bus, res, script_id: int, js_path: str, gen: int, fallback: bool
    ) -> None:
        try:
            bus.call_finish(res)
        except GLib.Error:
            if fallback and self._active and gen == self._gen:
                self._run(
                    script_id,
                    f"/Scripting/Script{script_id}",
                    js_path,
                    gen,
                    fallback=False,
                )
                return
            self._remove_file(js_path)
            return
        self._remove_file(js_path)
        if self._active and gen == self._gen:
            self._on_ready()

    def _handle_call(self, _conn, _sender, _path, _iface, method, params, invocation):
        invocation.return_value(None)
        if not self._active or method != "Move":
            return
        try:
            arg = params.unpack()[0]
        except (TypeError, IndexError):
            return
        self._on_pos(str(arg or ""))

    def stop(self) -> None:
        self._active = False
        self._gen += 1
        if self._bus is not None and self._reg_id:
            try:
                self._bus.unregister_object(self._reg_id)
            except GLib.Error:
                pass
            self._reg_id = 0
        if self._bus is not None and self._loaded:
            self._loaded = False
            try:
                self._bus.call_sync(
                    "org.kde.KWin",
                    "/Scripting",
                    "org.kde.kwin.Scripting",
                    "unloadScript",
                    GLib.Variant("(s)", (_KWIN_CURSOR_SCRIPT,)),
                    None,
                    Gio.DBusCallFlags.NONE,
                    500,
                    None,
                )
            except GLib.Error:
                pass
        self._remove_file(self._js_path)
        self._js_path = ""
        self._bus = None

    @staticmethod
    def _remove_file(path: str) -> None:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


class CursorService:
    """Tracks global cursor coordinates across KDE Wayland, Hyprland, Sway, and X11."""

    def __init__(
        self,
        on_moved: Callable[[float, float], None],
        on_active_changed: Callable[[bool], None] | None = None,
        backend: str | None = None,
    ):
        self._on_moved = on_moved
        self._on_active_changed = on_active_changed
        self._backend = backend or detect_cursor_backend()
        self._active = False
        self.global_active = False
        self._gen = 0
        self._last_pos: tuple[float, float] | None = None
        self._timer = 0
        self._poll_busy = False
        self._bus: Gio.DBusConnection | None = None
        self._kde_bridge: _KdeCursorBridge | None = None
        self._x11 = None
        self._x11_dpy = None
        self._x11_root = 0
        self._xdotool = shutil.which("xdotool") or ""

    def start(self) -> None:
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

    def stop(self) -> None:
        self._active = False
        self._gen += 1
        self._poll_busy = False
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if self._kde_bridge is not None:
            self._kde_bridge.stop()
            self._kde_bridge = None
        self._bus = None
        self._cleanup_x11()
        self._set_global_active(False)

    def _set_global_active(self, active: bool) -> None:
        if active != self.global_active:
            self.global_active = active
            if self._on_active_changed is not None:
                self._on_active_changed(active)

    def _emit_if_changed(self, x: float, y: float) -> None:
        if not self._active:
            return
        if (
            self._last_pos is not None
            and abs(x - self._last_pos[0]) < 1.5
            and abs(y - self._last_pos[1]) < 1.5
        ):
            return
        self._last_pos = (x, y)
        self._on_moved(x, y)

    def _start_kde(self, gen: int) -> None:
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self._bus = None
            self._active = False
            return
        self._kde_bridge = _KdeCursorBridge(
            on_pos=lambda raw: (
                (parsed := parse_pair(raw)) and self._emit_if_changed(*parsed)
            ),
            on_ready=lambda: (
                self._active and gen == self._gen and self._set_global_active(True)
            ),
        )
        if not self._kde_bridge.start(self._bus):
            self._kde_bridge = None
            self._active = False

    def _poll_tick(self) -> bool:
        if not self._active:
            return False
        if not self._poll_busy:
            self._poll_busy = True
            threading.Thread(
                target=self._poll_cursor_worker,
                args=(self._gen,),
                daemon=True,
                name="lostpile-cursor",
            ).start()
        return True

    def _poll_cursor_worker(self, gen: int) -> None:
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
                    pos = parse_hypr_cursor(out.stdout)
            elif self._backend == "sway":
                out = subprocess.run(
                    ["swaymsg", "-t", "get_seats"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=0.5,
                )
                if out.returncode == 0:
                    pos = parse_sway_cursor(out.stdout)
            elif self._backend == "x11" and self._xdotool:
                out = subprocess.run(
                    [self._xdotool, "getmouselocation", "--shell"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=0.5,
                )
                if out.returncode == 0:
                    pos = parse_xdotool_shell(out.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            pos = None
        finally:
            GLib.idle_add(self._apply_poll_pos, pos, gen)

    def _apply_poll_pos(self, pos: tuple[float, float] | None, gen: int) -> bool:
        self._poll_busy = False
        if self._active and gen == self._gen and pos is not None:
            self._emit_if_changed(*pos)
        return False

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

    def _cleanup_x11(self) -> None:
        if self._x11 is not None and self._x11_dpy:
            try:
                self._x11.XCloseDisplay(self._x11_dpy)
            except (OSError, ValueError):
                pass
        self._x11 = None
        self._x11_dpy = None
        self._x11_root = 0
