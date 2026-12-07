"""Qt Quick Preferences controller and window wrapper for LostPile."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore, QtGui, QtQml, QtQuick

from lostpile import __version__
from lostpile.core import config
from lostpile.ui.bridge import available_monitors
from lostpile.ui.fonts import ensure_fonts
from lostpile.ui.theme import build_theme_tokens

_PREF_QML = Path(__file__).resolve().parent / "qml" / "PreferencesWindow.qml"

THEME_PRESETS: tuple[tuple[str, str], ...] = (
    ("liquid-glass", "Smoke"),
    ("obsidian", "Card Stock"),
    ("frosted", "Vellum"),
    ("midnight", "Blueprint"),
)

SHAPE_PRESETS: tuple[tuple[str, str], ...] = (
    ("pill", "Capsule"),
    ("notch", "Notch"),
    ("squircle", "Card"),
    ("slim", "Slim"),
)

ACCENT_MODES: tuple[tuple[str, str], ...] = (
    ("auto", "Automatic"),
    ("artwork", "Album Art"),
    ("system", "Desktop Theme"),
    ("manual", "Manual"),
)

ACCENT_PRESETS: tuple[tuple[str, str], ...] = (
    ("#ff9f0a", "Amber"),
    ("#38bdf8", "Sky"),
    ("#34d399", "Mint"),
    ("#f472b6", "Rose"),
    ("#a78bfa", "Violet"),
    ("#fb7185", "Coral"),
    ("#22d3ee", "Cyan"),
)

MODULE_META: tuple[tuple[str, str, str], ...] = (
    ("media", "Media player", "Active MPRIS player controls and album art"),
    ("battery", "Battery & power", "Charger plug/unplug peeks and low-battery alerts"),
    (
        "osd",
        "Volume & brightness OSD",
        "On-screen peek bars for volume and display brightness",
    ),
    (
        "notifications",
        "Desktop notifications",
        "Mirror session notifications passively as peeks",
    ),
    (
        "eyes",
        "Mascot eyes",
        "Animated pill eyes that follow the cursor and sleep when idle",
    ),
)


class SettingsController(QtCore.QObject):
    """Reactive QObject backing ``PreferencesWindow.qml``."""

    changed = QtCore.Signal()

    def __init__(
        self,
        cfg: dict,
        on_apply: Callable[[dict], None],
        on_closed: Callable[[], None] | None = None,
        active_accent: str | None = None,
    ):
        super().__init__()
        self.cfg = config.normalize(cfg)
        self._on_apply = on_apply
        self._on_closed = on_closed
        self._active_accent = config.normalize_hex_color(
            active_accent, self.cfg.get("accent", "#ff9f0a")
        )
        self._syncing = False
        self._monitors = [("", "Automatic (Primary)")] + [
            (m, m) for m in available_monitors()
        ]
        self._font_display, self._font_mono = ensure_fonts()
        self._tokens = build_theme_tokens(self.cfg, self._active_accent)

    def _refresh_tokens(self) -> None:
        self._tokens = build_theme_tokens(self.cfg, self._active_accent)

    def _commit(self) -> None:
        clean = config.normalize(self.cfg)
        config.save(clean)
        self.cfg = clean
        self._refresh_tokens()
        self.changed.emit()
        self._on_apply(clean)

    def sync_external_config(self, cfg: dict) -> None:
        """Reflect external updates (e.g. DND toggles) cleanly without re-saving."""
        self._syncing = True
        try:
            self.cfg = config.normalize(cfg)
            self._refresh_tokens()
            self.changed.emit()
        finally:
            self._syncing = False

    def set_active_accent(self, accent: str) -> None:
        clean = config.normalize_hex_color(accent, self.cfg.get("accent", "#ff9f0a"))
        if clean != self._active_accent:
            self._active_accent = clean
            self._refresh_tokens()
            self.changed.emit()

    @QtCore.Slot(str, str)
    def setStr(self, key: str, value: str) -> None:
        if not self._syncing:
            self.cfg[key] = str(value)
            self._commit()

    @QtCore.Slot(str, bool)
    def setBool(self, key: str, value: bool) -> None:
        if not self._syncing:
            self.cfg[key] = bool(value)
            self._commit()

    @QtCore.Slot(str, int)
    def setInt(self, key: str, value: int) -> None:
        if not self._syncing:
            self.cfg[key] = int(value)
            self._commit()

    @QtCore.Slot(str, float)
    def setFloat(self, key: str, value: float) -> None:
        if not self._syncing:
            self.cfg[key] = float(value)
            self._commit()

    @QtCore.Slot(int)
    def selectMonitorIndex(self, idx: int) -> None:
        if not self._syncing and 0 <= idx < len(self._monitors):
            self.cfg["monitor"] = self._monitors[idx][0]
            self._commit()

    @QtCore.Slot(str, result=bool)
    def isModuleEnabled(self, key: str) -> bool:
        return bool(self.cfg.get("modules", {}).get(key, True))

    @QtCore.Slot(str, bool)
    def setModule(self, key: str, enabled: bool) -> None:
        if not self._syncing:
            self.cfg.setdefault("modules", {})[key] = bool(enabled)
            self._commit()

    @QtCore.Slot()
    def notifyClosed(self) -> None:
        if self._on_closed is not None:
            self._on_closed()

    # Properties
    @QtCore.Property(str, notify=changed)
    def layer(self) -> str:
        return str(self.cfg.get("layer", "top"))

    @QtCore.Property(bool, notify=changed)
    def overlapPanel(self) -> bool:
        return bool(self.cfg.get("overlap_panel", True))

    @QtCore.Property(int, notify=changed)
    def marginTop(self) -> int:
        return int(self.cfg.get("margin_top", 0))

    @QtCore.Property("QStringList", constant=True)
    def shapeKeys(self) -> list[str]:
        return [k for k, _label in SHAPE_PRESETS]

    @QtCore.Property("QStringList", constant=True)
    def shapeLabels(self) -> list[str]:
        return [label for _k, label in SHAPE_PRESETS]

    @QtCore.Property(str, notify=changed)
    def shape(self) -> str:
        return str(self.cfg.get("shape", "pill"))

    @QtCore.Property("QStringList", constant=True)
    def monitorLabels(self) -> list[str]:
        return [label for _k, label in self._monitors]

    @QtCore.Property(int, notify=changed)
    def monitorIndex(self) -> int:
        cur = str(self.cfg.get("monitor", ""))
        keys = [k for k, _label in self._monitors]
        return keys.index(cur) if cur in keys else 0

    @QtCore.Property("QStringList", constant=True)
    def themeKeys(self) -> list[str]:
        return [k for k, _label in THEME_PRESETS]

    @QtCore.Property("QStringList", constant=True)
    def themeLabels(self) -> list[str]:
        return [label for _k, label in THEME_PRESETS]

    @QtCore.Property(str, notify=changed)
    def theme(self) -> str:
        return str(self.cfg.get("theme", "liquid-glass"))

    @QtCore.Property(float, notify=changed)
    def opacity(self) -> float:
        return float(self.cfg.get("opacity", 0.96))

    @QtCore.Property("QStringList", constant=True)
    def accentModeKeys(self) -> list[str]:
        return [k for k, _label in ACCENT_MODES]

    @QtCore.Property("QStringList", constant=True)
    def accentModeLabels(self) -> list[str]:
        return [label for _k, label in ACCENT_MODES]

    @QtCore.Property(str, notify=changed)
    def accentMode(self) -> str:
        return str(self.cfg.get("accent_mode", "auto"))

    @QtCore.Property("QStringList", constant=True)
    def accentPresets(self) -> list[str]:
        return [h for h, _label in ACCENT_PRESETS]

    @QtCore.Property(str, notify=changed)
    def fallbackAccent(self) -> str:
        return str(self.cfg.get("accent", "#ff9f0a")).lower()

    @QtCore.Property(str, notify=changed)
    def accentColor(self) -> str:
        return self._active_accent

    @QtCore.Property(bool, notify=changed)
    def clock24h(self) -> bool:
        return bool(self.cfg.get("clock_24h", True))

    @QtCore.Property(float, notify=changed)
    def peekSeconds(self) -> float:
        return float(self.cfg.get("peek_seconds", 2.4))

    @QtCore.Property(bool, notify=changed)
    def dnd(self) -> bool:
        return bool(self.cfg.get("dnd", False))

    @QtCore.Property("QStringList", constant=True)
    def moduleKeys(self) -> list[str]:
        return [k for k, _t, _s in MODULE_META]

    @QtCore.Property("QStringList", constant=True)
    def moduleTitles(self) -> list[str]:
        return [t for _k, t, _s in MODULE_META]

    @QtCore.Property("QStringList", constant=True)
    def moduleSubtitles(self) -> list[str]:
        return [s for _k, _t, s in MODULE_META]

    # Archive Instrument type and card-stock tokens
    @QtCore.Property(str, constant=True)
    def fontDisplay(self) -> str:
        return self._font_display

    @QtCore.Property(str, constant=True)
    def fontMono(self) -> str:
        return self._font_mono

    @QtCore.Property(str, constant=True)
    def version(self) -> str:
        return __version__

    @QtCore.Property(QtGui.QColor, notify=changed)
    def paperColor(self) -> QtGui.QColor:
        return self._tokens.paper

    @QtCore.Property(QtGui.QColor, notify=changed)
    def paperHiColor(self) -> QtGui.QColor:
        return self._tokens.card_hi

    @QtCore.Property(QtGui.QColor, notify=changed)
    def inkColor(self) -> QtGui.QColor:
        return self._tokens.ink

    @QtCore.Property(QtGui.QColor, notify=changed)
    def mutedColor(self) -> QtGui.QColor:
        return self._tokens.muted

    @QtCore.Property(QtGui.QColor, notify=changed)
    def ruleColor(self) -> QtGui.QColor:
        return self._tokens.rule

    @QtCore.Property(QtGui.QColor, notify=changed)
    def ruleStrongColor(self) -> QtGui.QColor:
        return self._tokens.rule_strong

    @QtCore.Property(QtGui.QColor, notify=changed)
    def accentQColor(self) -> QtGui.QColor:
        return QtGui.QColor(self._tokens.accent)


class SettingsWindow:
    """Wrapper mounting ``PreferencesWindow.qml`` with clean toggle/close semantics."""

    def __init__(
        self,
        engine: QtQml.QQmlApplicationEngine,
        cfg: dict,
        on_apply: Callable[[dict], None],
        on_closed: Callable[[], None] | None = None,
        active_accent: str | None = None,
    ):
        self.controller = SettingsController(
            cfg, on_apply=on_apply, on_closed=on_closed, active_accent=active_accent
        )
        QtQml.QQmlEngine.setObjectOwnership(
            self.controller, QtQml.QQmlEngine.ObjectOwnership.CppOwnership
        )
        comp = QtQml.QQmlComponent(engine, QtCore.QUrl.fromLocalFile(str(_PREF_QML)))
        if comp.isError():
            msgs = "; ".join(err.toString() for err in comp.errors())
            raise RuntimeError(f"Failed to load PreferencesWindow.qml: {msgs}")

        root = comp.createWithInitialProperties({"settingsCtrl": self.controller})
        if not isinstance(root, QtQuick.QQuickWindow):
            raise RuntimeError(
                "PreferencesWindow.qml did not instantiate a QQuickWindow"
            )
        QtQml.QQmlEngine.setObjectOwnership(
            root, QtQml.QQmlEngine.ObjectOwnership.CppOwnership
        )
        self.controller.setParent(root)
        self._comp = comp
        self._win: QtQuick.QQuickWindow | None = root

    def present(self) -> None:
        if self._win is not None:
            self._win.show()
            self._win.raise_()
            self._win.requestActivate()

    def close(self) -> None:
        if self._win is not None:
            self._win.close()
            self._win.deleteLater()
            self._win = None
        app = QtCore.QCoreApplication.instance()
        if app is not None:
            app.processEvents()

    def sync_external_config(self, cfg: dict) -> None:
        self.controller.sync_external_config(cfg)

    def set_active_accent(self, accent: str) -> None:
        self.controller.set_active_accent(accent)
