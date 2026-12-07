"""KDE KWin / Wayland native frosted-backdrop blur helpers via KF6WindowSystem."""

from __future__ import annotations

import ctypes

import shiboken6
from PySide6 import QtCore, QtGui

_KWIN_BLUR_FN = None
_KWIN_CHECKED = False
_KWINDOWSYSTEM_PATH = "/usr/lib64/libKF6WindowSystem.so.6"
_BLUR_SYMBOL = "_ZN14KWindowEffects16enableBlurBehindEP7QWindowbRK7QRegion"


def _load_blur_fn():
    global _KWIN_BLUR_FN, _KWIN_CHECKED
    if _KWIN_CHECKED:
        return _KWIN_BLUR_FN
    _KWIN_CHECKED = True
    for lib_name in (_KWINDOWSYSTEM_PATH, "libKF6WindowSystem.so.6"):
        try:
            lib = ctypes.CDLL(lib_name)
            fn = getattr(lib, _BLUR_SYMBOL, None)
            if fn is not None:
                fn.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_void_p]
                fn.restype = ctypes.c_bool
                _KWIN_BLUR_FN = fn
                break
        except OSError:
            continue
    return _KWIN_BLUR_FN


def build_rounded_region(
    x: float,
    y: float,
    w: float,
    h: float,
    top_radius: float,
    bottom_radius: float | None = None,
) -> QtGui.QRegion:
    """Build an integer QRegion matching capsules, squircles, or flat-top notches."""
    iw = max(1, round(w))
    ih = max(1, round(h))
    ix = round(x)
    iy = round(y)
    rb_raw = top_radius if bottom_radius is None else bottom_radius
    rt = max(0.0, min(float(top_radius), iw / 2.0, ih / 2.0))
    rb = max(0.0, min(float(rb_raw), iw / 2.0, ih / 2.0))

    path = QtGui.QPainterPath()
    if abs(rt - rb) < 0.5:
        if rt < 0.5:
            return QtGui.QRegion(ix, iy, iw, ih)
        path.addRoundedRect(QtCore.QRectF(ix, iy, iw, ih), rt, rt)
    else:
        # Flat or distinct top corners, rounded bottom corners (top-attached notch)
        left, top, right, bot = float(ix), float(iy), float(ix + iw), float(iy + ih)
        path.moveTo(left + rt, top)
        path.lineTo(right - rt, top)
        if rt > 0.5:
            path.arcTo(right - 2 * rt, top, 2 * rt, 2 * rt, 90, -90)
        path.lineTo(right, bot - rb)
        if rb > 0.5:
            path.arcTo(right - 2 * rb, bot - 2 * rb, 2 * rb, 2 * rb, 0, -90)
        path.lineTo(left + rb, bot)
        if rb > 0.5:
            path.arcTo(left, bot - 2 * rb, 2 * rb, 2 * rb, 270, -90)
        path.lineTo(left, top + rt)
        if rt > 0.5:
            path.arcTo(left, top, 2 * rt, 2 * rt, 180, -90)
        path.closeSubpath()

    poly = path.toFillPolygon().toPolygon()
    reg = QtGui.QRegion(poly)
    return reg if not reg.isEmpty() else QtGui.QRegion(ix, iy, iw, ih)


class BlurController:
    """Keeps compositor behind-window frosted blur aligned with the animated pill region."""

    def __init__(self) -> None:
        self._window: QtGui.QWindow | None = None
        self._last_key: tuple[int, int, int, int, int, int] | None = None

    def attach(self, window: QtGui.QWindow | None) -> None:
        self._window = window
        self._last_key = None

    def update(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        top_radius: float,
        bottom_radius: float | None = None,
        enabled: bool = True,
    ) -> bool:
        if self._window is None or w < 2.0 or h < 2.0:
            return False
        rb = top_radius if bottom_radius is None else bottom_radius
        key = (
            (round(x), round(y), round(w), round(h), round(top_radius), round(rb))
            if enabled
            else (-1, 0, 0, 0, 0, 0)
        )
        if key == self._last_key:
            return True
        fn = _load_blur_fn()
        if fn is None:
            return False
        try:
            reg = (
                build_rounded_region(x, y, w, h, top_radius, rb)
                if enabled
                else QtGui.QRegion()
            )
            win_ptr = shiboken6.getCppPointer(self._window)[0]
            reg_ptr = shiboken6.getCppPointer(reg)[0]
            ok = bool(fn(win_ptr, bool(enabled), reg_ptr))
            if ok:
                self._last_key = key
            return ok
        except (RuntimeError, TypeError, ValueError):
            return False
