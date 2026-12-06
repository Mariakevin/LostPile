"""LostPile — a Linux desktop Dynamic Island."""

from __future__ import annotations

import ctypes

APP_ID = "io.github.lostpile.LostPile"
APP_NAME = "LostPile"
CLI_NAME = "lost-pile"
__version__ = "0.1.0"


def preload_layer_shell() -> bool:
    """Load libgtk4-layer-shell globally before GTK pulls in libwayland-client.

    Without RTLD_GLOBAL preloading, gtk4-layer-shell cannot interpose Wayland
    surface role calls in Python GI and windows open centered instead of anchored.
    """
    try:
        ctypes.CDLL("libgtk4-layer-shell.so.0", mode=ctypes.RTLD_GLOBAL)
        return True
    except OSError:
        return False


_LAYER_SHELL_PRELOADED = preload_layer_shell()
