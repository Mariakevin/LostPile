"""Automatic desktop & album-art accent color extraction for LostPile."""

from __future__ import annotations

import colorsys
import os
import re
from collections.abc import Callable, Iterable
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")

from gi.repository import GdkPixbuf, Gio, GLib

_PORTAL_BUS = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_PORTAL_SETTINGS = "org.freedesktop.portal.Settings"
_KDEGLOBALS_RGB_RE = re.compile(r"^\s*BackgroundNormal\s*=\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)")


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def boost_accent_for_dark_ui(r: int, g: int, b: int) -> str:
    """Keep extracted accent vibrant and legible against LostPile's dark glass."""
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    if s > 0.08:
        s = max(0.55, min(0.95, s))
    l = max(0.50, min(0.72, l))
    nr, ng, nb = colorsys.hls_to_rgb(h, l, s)
    return _rgb_to_hex(round(nr * 255), round(ng * 255), round(nb * 255))


def score_and_pick_accent(samples: Iterable[tuple[int, int, int]]) -> str | None:
    """Pick the most vivid dominant hue bucket from RGB ``0..255`` samples."""
    buckets: dict[int, list[float]] = {}
    for r, g, b in samples:
        hi = max(r, g, b)
        lo = min(r, g, b)
        if hi < 32 or (lo > 228 and (hi - lo) < 25):
            continue
        _h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        if s < 0.16 or l < 0.12 or l > 0.90:
            continue
        # 24 hue bins (15 degrees each) weighted heavily by chroma/saturation
        bin_idx = int(_h * 24) % 24
        weight = 0.25 + (s * s) * (1.0 - abs(l - 0.55))
        acc = buckets.get(bin_idx)
        if acc is None:
            buckets[bin_idx] = [weight, r * weight, g * weight, b * weight]
        else:
            acc[0] += weight
            acc[1] += r * weight
            acc[2] += g * weight
            acc[3] += b * weight

    if not buckets:
        return None
    best = max(buckets.values(), key=lambda entry: entry[0])
    total = best[0]
    if total <= 0:
        return None
    return boost_accent_for_dark_ui(
        round(best[1] / total),
        round(best[2] / total),
        round(best[3] / total),
    )


def extract_artwork_accent(path: str) -> str | None:
    """Extract a crisp accent hex color from an image file using GdkPixbuf."""
    if not path or not os.path.isfile(path):
        return None
    try:
        pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 24, 24, False)
    except GLib.Error:
        return None

    width = pix.get_width()
    height = pix.get_height()
    channels = pix.get_n_channels()
    stride = pix.get_rowstride()
    has_alpha = pix.get_has_alpha()
    data = pix.get_pixels()
    if channels < 3 or width <= 0 or height <= 0:
        return None

    samples: list[tuple[int, int, int]] = []
    for y in range(height):
        row = y * stride
        for x in range(width):
            off = row + x * channels
            if off + 2 >= len(data):
                break
            if has_alpha and channels >= 4 and data[off + 3] < 128:
                continue
            samples.append((data[off], data[off + 1], data[off + 2]))
    return score_and_pick_accent(samples)


def parse_portal_accent(value) -> str | None:
    """Parse XDG Portal ``accent-color`` (r, g, b) floats in ``0.0..1.0``."""
    # Variant ReadOne may return (ddd), Read may wrap it in a variant tuple.
    while isinstance(value, (list, tuple)) and len(value) == 1:
        value = value[0]
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        return None
    try:
        r, g, b = float(value[0]), float(value[1]), float(value[2])
    except (TypeError, ValueError):
        return None
    if not all(0.0 <= ch <= 1.0 for ch in (r, g, b)):
        return None
    return boost_accent_for_dark_ui(round(r * 255), round(g * 255), round(b * 255))


def parse_kdeglobals_accent(content: str) -> str | None:
    """Fallback parser reading ``[Colors:Selection] BackgroundNormal`` from kdeglobals."""
    in_section = False
    for line in (content or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_section = stripped == "[Colors:Selection]"
            continue
        if in_section:
            match = _KDEGLOBALS_RGB_RE.match(line)
            if match:
                r, g, b = int(match.group(1)), int(match.group(2)), int(match.group(3))
                if all(0 <= c <= 255 for c in (r, g, b)):
                    return boost_accent_for_dark_ui(r, g, b)
    return None


def read_kdeglobals_accent(path: Path | None = None) -> str | None:
    cfg_home = os.environ.get("XDG_CONFIG_HOME", "").strip()
    root = Path(cfg_home).expanduser() if cfg_home else Path.home() / ".config"
    target = path if path is not None else root / "kdeglobals"
    try:
        return parse_kdeglobals_accent(target.read_text(encoding="utf-8", errors="ignore"))
    except OSError:
        return None


class AccentService:
    """Tracks desktop accent color changes via XDG Desktop Portal + kdeglobals fallback."""

    def __init__(self, on_change: Callable[[str | None], None]):
        self._on_change = on_change
        self._bus: Gio.DBusConnection | None = None
        self._sub_id = 0
        self._stopped = True
        self._gen = 0
        self._system_accent: str | None = None

    @property
    def system_accent(self) -> str | None:
        return self._system_accent

    def start(self) -> None:
        if not self._stopped:
            return
        self._stopped = False
        self._gen += 1
        gen = self._gen

        fallback = read_kdeglobals_accent()
        if fallback:
            self._system_accent = fallback
            self._on_change(fallback)

        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return
        if self._stopped or gen != self._gen:
            return

        self._bus = bus
        self._sub_id = bus.signal_subscribe(
            _PORTAL_BUS,
            _PORTAL_SETTINGS,
            "SettingChanged",
            _PORTAL_PATH,
            "org.freedesktop.appearance",
            Gio.DBusSignalFlags.NONE,
            self._on_setting_changed,
        )
        bus.call(
            _PORTAL_BUS,
            _PORTAL_PATH,
            _PORTAL_SETTINGS,
            "ReadOne",
            GLib.Variant("(ss)", ("org.freedesktop.appearance", "accent-color")),
            GLib.VariantType.new("(v)"),
            Gio.DBusCallFlags.NONE,
            1500,
            None,
            lambda conn, res: self._on_read_one(conn, res, gen),
        )

    def stop(self) -> None:
        self._stopped = True
        self._gen += 1
        if self._bus is not None and self._sub_id:
            self._bus.signal_unsubscribe(self._sub_id)
        self._sub_id = 0
        self._bus = None

    def _on_read_one(self, conn: Gio.DBusConnection, res, gen: int) -> None:
        if self._stopped or gen != self._gen:
            return
        try:
            val = conn.call_finish(res).unpack()[0]
        except GLib.Error:
            return
        color = parse_portal_accent(val)
        if color and color != self._system_accent:
            self._system_accent = color
            self._on_change(color)

    def _on_setting_changed(
        self, _conn, _sender, _path, _iface, _signal, params
    ) -> None:
        if self._stopped:
            return
        try:
            namespace, key, val = params.unpack()
        except (GLib.Error, TypeError, ValueError):
            return
        if namespace == "org.freedesktop.appearance" and key == "accent-color":
            color = parse_portal_accent(val) or read_kdeglobals_accent()
            if color != self._system_accent:
                self._system_accent = color
                self._on_change(color)
