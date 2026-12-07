"""HiDPI-aware tinted freedesktop/system icon provider for Qt Quick UI."""

from __future__ import annotations

import os
import urllib.parse

from PySide6 import QtCore, QtGui, QtQuick

from lostpile.core.config import normalize_hex_color

_SYSTEM_ICON_DIRS = (
    "/usr/share/icons",
    os.path.expanduser("~/.local/share/icons"),
)
_PREFERRED_THEMES = ("breeze", "Breeze", "breeze-dark", "Adwaita", "Papirus", "hicolor")
_theme_ready = False

_FALLBACK_ICONS: dict[str, tuple[str, ...]] = {
    "notifications-symbolic": ("notifications", "preferences-system-notifications"),
    "notifications-disabled-symbolic": (
        "notifications-disabled",
        "notification-disabled",
        "notifications-symbolic",
    ),
    "emblem-system-symbolic": ("configure", "settings-configure", "preferences-system"),
    "window-close-symbolic": ("window-close", "edit-clear", "dialog-close"),
    "media-playback-start-symbolic": ("media-playback-start",),
    "media-playback-pause-symbolic": ("media-playback-pause",),
    "media-skip-backward-symbolic": ("media-skip-backward",),
    "media-skip-forward-symbolic": ("media-skip-forward",),
    "audio-volume-muted-symbolic": ("audio-volume-muted",),
    "audio-volume-low-symbolic": ("audio-volume-low",),
    "audio-volume-medium-symbolic": ("audio-volume-medium",),
    "audio-volume-high-symbolic": ("audio-volume-high",),
    "display-brightness-symbolic": ("display-brightness", "brightness-high"),
    "battery-charging-symbolic": ("battery-charging", "battery-good-charging"),
    "battery-caution-symbolic": ("battery-caution", "battery-low"),
}


def _ensure_icon_theme() -> None:
    """Bootstrap a usable freedesktop icon theme when Qt starts without one."""
    global _theme_ready
    if _theme_ready:
        return
    if QtGui.QGuiApplication.instance() is None:
        return
    try:
        paths = list(QtGui.QIcon.themeSearchPaths())
        missing = [p for p in _SYSTEM_ICON_DIRS if p not in paths]
        if missing:
            paths.extend(missing)
            QtGui.QIcon.setThemeSearchPaths(paths)

        if not QtGui.QIcon.themeName():
            for theme in _PREFERRED_THEMES:
                if any(
                    os.path.isfile(os.path.join(base, theme, "index.theme"))
                    for base in paths
                ):
                    QtGui.QIcon.setThemeName(theme)
                    break
    except Exception:
        pass
    _theme_ready = True


def resolve_themed_icon(name: str) -> QtGui.QIcon:
    """Resolve an icon name with clean fallback names across Breeze and Adwaita."""
    _ensure_icon_theme()
    clean = (name or "").strip()
    candidates = [clean] + list(_FALLBACK_ICONS.get(clean, ()))
    for cand in candidates:
        if not cand:
            continue
        icon = QtGui.QIcon.fromTheme(cand)
        if not icon.isNull():
            return icon
    return QtGui.QIcon()


def render_tinted_icon(name: str, color_hex: str, size: int = 18) -> QtGui.QImage:
    """Render a theme icon tinted to ``color_hex`` on a crisp transparent ARGB canvas."""
    px = max(12, min(128, int(size)))
    img = QtGui.QImage(px, px, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QtCore.Qt.GlobalColor.transparent)

    icon = resolve_themed_icon(name)
    candidate = QtGui.QColor(color_hex or "")
    tint = (
        candidate
        if candidate.isValid()
        else QtGui.QColor(normalize_hex_color(color_hex, "#f5f6fa"))
    )
    painter = QtGui.QPainter(img)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)

    if not icon.isNull():
        pm = icon.pixmap(QtCore.QSize(px, px))
        if not pm.isNull():
            painter.drawPixmap(0, 0, px, px, pm)
            painter.setCompositionMode(
                QtGui.QPainter.CompositionMode.CompositionMode_SourceIn
            )
            painter.fillRect(0, 0, px, px, tint)
            painter.end()
            return img

    # Clean geometric fallback if system icon theme is minimal/headless
    painter.setPen(QtGui.QPen(tint, max(1.4, px * 0.11)))
    m = px * 0.25
    painter.drawEllipse(QtCore.QRectF(m, m, px - 2 * m, px - 2 * m))
    painter.end()
    return img


class TintedIconProvider(QtQuick.QQuickImageProvider):
    """QML ``image://lpicon/<icon-name>?color=<hex>`` provider for crisp monochrome tinting."""

    def __init__(self) -> None:
        super().__init__(QtQuick.QQuickImageProvider.ImageType.Image)

    def requestImage(
        self, img_id: str, size: QtCore.QSize, requested_size: QtCore.QSize
    ):
        parsed = urllib.parse.urlsplit(img_id)
        name = urllib.parse.unquote(parsed.path or "")
        qs = urllib.parse.parse_qs(parsed.query)
        hex_col = qs.get("color", ["f5f6fa"])[0]
        if not hex_col.startswith("#"):
            hex_col = f"#{hex_col}"
        px = (
            max(requested_size.width(), requested_size.height())
            if requested_size.width() > 0 or requested_size.height() > 0
            else 32
        )
        img = render_tinted_icon(name, hex_col, px)
        if size is not None:
            size.setWidth(img.width())
            size.setHeight(img.height())
        return img
