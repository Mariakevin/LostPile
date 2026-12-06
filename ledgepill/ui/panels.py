"""Secondary panels for the expanded card (re-export facade)."""

from __future__ import annotations

from ledgepill.ui.panel_ai import AiDevPanel
from ledgepill.ui.panel_camera import CameraMirror
from ledgepill.ui.panel_shared import (
    _badge,
    _clear_children,
    _icon_btn,
    _scroll_box,
    _section_card,
    _section_title,
    _set_css_class,
    build_dock_tile,
)
from ledgepill.ui.panels_system import ConnectivityPanel

__all__ = [
    "AiDevPanel",
    "CameraMirror",
    "ConnectivityPanel",
    "_badge",
    "_clear_children",
    "_icon_btn",
    "_scroll_box",
    "_section_card",
    "_section_title",
    "_set_css_class",
    "build_dock_tile",
]
