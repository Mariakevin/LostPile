import os
import re
import time
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6 import QtCore, QtGui, QtQml

import lostpile
from lostpile.app import CLI_OPTIONS, resolve_active_accent
from lostpile.core import config
from lostpile.core.config import (
    VALID_ACCENT_MODES,
    VALID_MODULES,
    VALID_SHAPES,
    VALID_THEMES,
)
from lostpile.services.mpris import TrackState
from lostpile.ui.blur import BlurController, build_rounded_region
from lostpile.ui.bridge import (
    IslandController,
    available_monitors,
    battery_color_for_state,
    format_clock,
    format_duration_us,
    resolve_layer_name,
    resolve_shape_name,
    select_screen,
)
from lostpile.ui.fonts import ensure_fonts
from lostpile.ui.icons import (
    TintedIconProvider,
    _ensure_icon_theme,
    render_tinted_icon,
    resolve_themed_icon,
)
from lostpile.ui.settings import (
    ACCENT_MODES,
    MODULE_META,
    SHAPE_PRESETS,
    THEME_PRESETS,
    SettingsWindow,
)
from lostpile.ui.window import IslandWindow


def _ensure_qt_app() -> QtGui.QGuiApplication:
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


_ICON_THEME_ROOTS = ("/usr/share/icons", os.path.expanduser("~/.local/share/icons"))
_ICON_THEME_NAMES = ("breeze", "Breeze", "breeze-dark", "Adwaita", "Papirus", "hicolor")


def _any_icon_theme_installed() -> bool:
    return any(
        os.path.isfile(os.path.join(root, name, "index.theme"))
        for root in _ICON_THEME_ROOTS
        for name in _ICON_THEME_NAMES
    )


class _FakeScreen:
    def __init__(self, name: str):
        self._name = name

    def name(self) -> str:
        return self._name


class UiHelpersTest(unittest.TestCase):
    def test_format_clock_and_duration(self):
        sample = time.strptime("2026-12-06 14:05:30", "%Y-%m-%d %H:%M:%S")
        self.assertEqual(format_clock(True, now=sample), "14:05")
        self.assertEqual(format_clock(False, now=sample), "02:05")

        self.assertEqual(format_duration_us(95_000_000), "1:35")
        self.assertEqual(format_duration_us(3_665_000_000), "1:01:05")

    def test_select_screen_and_layer_mapping(self):
        dp1 = _FakeScreen("DP-1")
        hdmi = _FakeScreen("HDMI-A-1")

        self.assertIsNone(select_screen([dp1, hdmi], ""))
        self.assertIsNone(select_screen([dp1, hdmi], "DP-2"))
        self.assertIs(select_screen([dp1, hdmi], "HDMI-A-1"), hdmi)
        self.assertIsNone(select_screen([], "DP-1"))
        self.assertEqual(available_monitors([dp1, hdmi]), ["DP-1", "HDMI-A-1"])

        self.assertEqual(resolve_layer_name({"layer": "overlay"}), "overlay")
        self.assertEqual(resolve_layer_name({"layer": "top"}), "top")
        self.assertEqual(resolve_layer_name({"layer": "other"}), "top")
        self.assertEqual(resolve_shape_name({"shape": "notch"}), "notch")
        self.assertEqual(resolve_shape_name({"shape": "invalid"}), "pill")

    def test_resolve_active_accent_modes(self):
        cfg = {"accent_mode": "auto", "accent": "#ff9f0a"}
        self.assertEqual(resolve_active_accent(cfg, "#112233", "#445566"), "#112233")
        self.assertEqual(resolve_active_accent(cfg, "", "#445566"), "#445566")
        self.assertEqual(resolve_active_accent(cfg, "", ""), "#ff9f0a")

        self.assertEqual(
            resolve_active_accent(
                {"accent_mode": "system", "accent": "#ff9f0a"}, "#112233", "#445566"
            ),
            "#445566",
        )
        self.assertEqual(
            resolve_active_accent(
                {"accent_mode": "artwork", "accent": "#ff9f0a"}, "", "#445566"
            ),
            "#ff9f0a",
        )
        self.assertEqual(
            resolve_active_accent(
                {"accent_mode": "manual", "accent": "#ABCDEF"}, "#112233", "#445566"
            ),
            "#abcdef",
        )

    def test_cli_options_and_settings_metadata(self):
        names = [opt[0] for opt in CLI_OPTIONS]
        self.assertEqual(
            names,
            ["toggle", "settings", "dnd", "notify", "smoke-test", "quit", "version"],
        )
        self.assertEqual(tuple(k for k, _, _ in MODULE_META), VALID_MODULES)
        self.assertEqual(tuple(k for k, _ in ACCENT_MODES), VALID_ACCENT_MODES)
        self.assertEqual(tuple(k for k, _ in SHAPE_PRESETS), VALID_SHAPES)
        self.assertEqual(tuple(k for k, _ in THEME_PRESETS), VALID_THEMES)

    def test_release_metadata_versions_match_and_shaders_present(self):
        root = Path(__file__).resolve().parent.parent
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        version = pyproject["project"]["version"]
        self.assertEqual(version, lostpile.__version__)

        xml_root = ET.fromstring(
            (root / "data" / "io.github.lostpile.LostPile.metainfo.xml").read_text(
                encoding="utf-8"
            )
        )
        rel = xml_root.find("./releases/release")
        self.assertIsNotNone(rel)
        self.assertEqual(rel.attrib.get("version"), version)

        spec = (root / "packaging" / "lost-pile.spec").read_text(encoding="utf-8")
        m = re.search(r"^Version:\s+(\S+)", spec, re.MULTILINE)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), version)

        shader_dir = root / "lostpile" / "ui" / "shaders"
        self.assertTrue((shader_dir / "glass_shell.vert.qsb").is_file())
        self.assertTrue((shader_dir / "glass_shell.frag.qsb").is_file())

    def test_battery_colors_blur_region_and_tinted_icon_provider(self):
        _ensure_qt_app()
        self.assertEqual(
            battery_color_for_state(-1.0, False, "#ff9f0a"),
            QtGui.QColor(127, 166, 184, 255),
        )
        self.assertEqual(
            battery_color_for_state(50.0, True, "#ff9f0a"), QtGui.QColor("#ff9f0a")
        )
        self.assertEqual(
            battery_color_for_state(15.0, False, "#ff9f0a"),
            QtGui.QColor(192, 69, 47, 255),
        )
        self.assertEqual(
            battery_color_for_state(72.0, False, "#ff9f0a"),
            QtGui.QColor(110, 154, 99, 255),
        )

        reg = build_rounded_region(14, 0, 180, 36, 18)
        self.assertFalse(reg.isEmpty())
        notch_reg = build_rounded_region(14, 0, 180, 36, 0, 17)
        self.assertFalse(notch_reg.isEmpty())
        blur = BlurController()
        self.assertFalse(blur.update(0, 0, 100, 36, 18, enabled=True))

        img = render_tinted_icon("notifications-symbolic", "#ff9f0a", 24)
        self.assertEqual((img.width(), img.height()), (24, 24))
        provider = TintedIconProvider()
        sz = QtCore.QSize()
        out = provider.requestImage(
            "notifications-symbolic?color=ff9f0a", sz, QtCore.QSize(20, 20)
        )
        self.assertEqual((out.width(), out.height()), (20, 20))

    @unittest.skipUnless(
        _any_icon_theme_installed(), "no freedesktop icon theme installed"
    )
    def test_icon_theme_bootstrap_resolves_distinct_glyphs(self):
        _ensure_qt_app()
        _ensure_icon_theme()

        if os.path.isdir("/usr/share/icons"):
            self.assertIn("/usr/share/icons", QtGui.QIcon.themeSearchPaths())
        self.assertNotEqual(QtGui.QIcon.themeName(), "")
        self.assertFalse(resolve_themed_icon("window-close-symbolic").isNull())

        close_img = render_tinted_icon("window-close-symbolic", "#ff9f0a", 24)
        play_img = render_tinted_icon("media-playback-start-symbolic", "#ff9f0a", 24)
        self.assertNotEqual(
            close_img.constBits().tobytes(), play_img.constBits().tobytes()
        )

    def test_bundled_fonts_exist_and_load(self):
        root = Path(__file__).resolve().parent.parent
        font_dir = root / "lostpile" / "ui" / "fonts"
        for name in (
            "InstrumentSerif-Regular.ttf",
            "IBMPlexMono-Regular.ttf",
            "IBMPlexMono-Medium.ttf",
            "IBMPlexMono-SemiBold.ttf",
        ):
            path = font_dir / name
            self.assertTrue(path.is_file(), f"missing bundled font {name}")
            self.assertGreater(path.stat().st_size, 20_000, f"font too small {name}")

        _ensure_qt_app()
        families = ensure_fonts()
        self.assertEqual(len(families), 2)
        self.assertTrue(all(families))

    def test_qml_island_and_settings_windows_instantiate_cleanly(self):
        _ensure_qt_app()
        eng = QtQml.QQmlApplicationEngine()
        eng.addImageProvider("lpicon", TintedIconProvider())

        iw = IslandWindow(eng, config.normalize({}))
        sw = SettingsWindow(eng, config.normalize({}), on_apply=lambda _c: None)
        self.assertEqual(iw.state.mode, "pill")
        iw.set_battery(82.0, False)
        self.assertTrue(iw.controller.pillShowBattery)
        self.assertEqual(iw.controller.batteryText, "82%")
        iw.set_track(
            TrackState(
                bus_name="org.mpris.MediaPlayer2.spotify",
                title="Track",
                artist="Artist",
                playing=True,
                length_us=180_000_000,
                can_seek=True,
            )
        )
        self.assertTrue(iw.controller.hasTrack)
        self.assertEqual(iw.controller.durationText, "3:00")
        for shape in VALID_SHAPES:
            iw.apply_config(config.normalize({"shape": shape}))
            self.assertEqual(iw.controller.shape, shape)
        iw.close()
        sw.close()


if __name__ == "__main__":
    unittest.main()
