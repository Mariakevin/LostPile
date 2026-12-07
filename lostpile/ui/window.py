"""Top-center Qt Quick LayerShellQt island window wrapper for LostPile."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore, QtQml, QtQuick

from lostpile.core.peek_queue import PeekEvent
from lostpile.services.mpris import TrackState
from lostpile.ui.bridge import (
    IslandController,
    available_monitors,
    resolve_layer_name,
    select_screen,
)

_QML_PATH = Path(__file__).resolve().parent / "qml" / "IslandWindow.qml"

__all__ = [
    "IslandWindow",
    "available_monitors",
    "resolve_layer_name",
    "select_screen",
]


class IslandWindow(QtCore.QObject):
    """Owns ``IslandController`` and mounts ``IslandWindow.qml`` into a Qt Quick engine."""

    def __init__(
        self,
        engine: QtQml.QQmlApplicationEngine,
        cfg: dict,
        on_toggle_dnd: Callable[[], None] | None = None,
        on_open_settings: Callable[[], None] | None = None,
        on_media_action: Callable[[str], None] | None = None,
        on_query_position: Callable[[Callable[[int], None]], None] | None = None,
        on_seek: Callable[[str, int, int], None] | None = None,
        on_eyes_active: Callable[[bool], None] | None = None,
    ):
        super().__init__()
        self.controller = IslandController(
            cfg,
            on_toggle_dnd=on_toggle_dnd,
            on_open_settings=on_open_settings,
            on_media_action=on_media_action,
            on_query_position=on_query_position,
            on_seek=on_seek,
            on_eyes_active=on_eyes_active,
        )
        self._engine = engine
        self._qml_window: QtQuick.QQuickWindow | None = None

        QtQml.QQmlEngine.setObjectOwnership(
            self.controller, QtQml.QQmlEngine.ObjectOwnership.CppOwnership
        )
        comp = QtQml.QQmlComponent(engine, QtCore.QUrl.fromLocalFile(str(_QML_PATH)))
        if comp.isError():
            msgs = "; ".join(err.toString() for err in comp.errors())
            raise RuntimeError(f"Failed to load IslandWindow.qml: {msgs}")

        root = comp.createWithInitialProperties({"controller": self.controller})
        if not isinstance(root, QtQuick.QQuickWindow):
            raise RuntimeError("IslandWindow.qml did not instantiate a QQuickWindow")

        QtQml.QQmlEngine.setObjectOwnership(
            root, QtQml.QQmlEngine.ObjectOwnership.CppOwnership
        )
        self.controller.setParent(root)
        self._comp = comp
        self._qml_window = root
        self.controller.attach_window(root)

    @property
    def state(self):
        return self.controller.state

    @property
    def eyes_active(self) -> bool:
        return bool(self.controller._eyes_active)

    def get_visible(self) -> bool:
        return bool(self._qml_window is not None and self._qml_window.isVisible())

    def present(self) -> None:
        if self._qml_window is not None:
            self._qml_window.show()

    def expand(self) -> None:
        self.controller.expand()

    def collapse(self) -> None:
        self.controller.collapse()

    def toggle(self) -> str:
        return self.controller.toggle()

    def push_peek(self, event: PeekEvent) -> None:
        self.controller.push_peek(event)

    def set_accent(self, accent: str) -> None:
        self.controller.set_accent(accent)

    def set_track(self, track: TrackState | None) -> None:
        self.controller.set_track(track)

    def set_battery(self, percent: float, charging: bool) -> None:
        self.controller.set_battery(percent, charging)

    def set_recent_notification(self, title: str, body: str) -> None:
        self.controller.set_recent_notification(title, body)

    def set_settings_open(self, opened: bool) -> None:
        self.controller.set_settings_open(opened)

    def apply_config(self, cfg: dict) -> None:
        self.controller.apply_config(cfg)

    def set_global_cursor_active(self, active: bool) -> None:
        self.controller.set_global_cursor_active(active)

    def set_global_cursor(self, nx: float, ny: float) -> None:
        self.controller.set_global_cursor(nx, ny)

    def close(self) -> None:
        self.controller.shutdown()
        if self._qml_window is not None:
            self._qml_window.close()
            self._qml_window.deleteLater()
            self._qml_window = None
        app = QtCore.QCoreApplication.instance()
        if app is not None:
            app.processEvents()
