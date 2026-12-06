import time
import unittest

import lostpile
from gi.repository import Gtk, Gtk4LayerShell

from lostpile.app import CLI_OPTIONS
from lostpile.ui.pill import format_clock
from lostpile.ui.window import IslandWindow, _first_monitor, resolve_layer, select_monitor


class _FakeMonitor:
    def __init__(self, connector: str):
        self._connector = connector

    def get_connector(self) -> str:
        return self._connector


class _FakeMonitorModel:
    def __init__(self, items):
        self._items = items

    def get_n_items(self) -> int:
        return len(self._items)

    def get_item(self, idx: int):
        return self._items[idx]


class _FakeDisplay:
    def __init__(self, items):
        self._model = _FakeMonitorModel(items)

    def get_monitors(self):
        return self._model


class UiHelpersTest(unittest.TestCase):
    def test_format_clock_24h_and_12h(self):
        sample = time.strptime("2026-12-06 14:05:30", "%Y-%m-%d %H:%M:%S")
        self.assertEqual(format_clock(True, now=sample), "14:05")
        self.assertEqual(format_clock(False, now=sample), "02:05")

    def test_select_monitor_by_connector_and_primary_fallback(self):
        dp1 = _FakeMonitor("DP-1")
        hdmi = _FakeMonitor("HDMI-A-1")
        disp = _FakeDisplay([dp1, hdmi])

        self.assertIsNone(select_monitor(disp, ""))
        self.assertIsNone(select_monitor(disp, "DP-2"))
        self.assertIs(select_monitor(disp, "HDMI-A-1"), hdmi)
        self.assertIsNone(select_monitor(None, "DP-1"))

        self.assertIs(_first_monitor(disp), dp1)
        self.assertIsNone(_first_monitor(_FakeDisplay([])))
        self.assertIsNone(_first_monitor(None))

    def test_resolve_layer_mapping(self):
        self.assertEqual(resolve_layer({"layer": "overlay"}), Gtk4LayerShell.Layer.OVERLAY)
        self.assertEqual(resolve_layer({"layer": "top"}), Gtk4LayerShell.Layer.TOP)
        self.assertEqual(resolve_layer({"layer": "other"}), Gtk4LayerShell.Layer.TOP)

    def test_layer_shell_preloaded_and_window_class(self):
        self.assertTrue(lostpile._LAYER_SHELL_PRELOADED)
        self.assertTrue(issubclass(IslandWindow, Gtk.Window))
        self.assertFalse(issubclass(IslandWindow, Gtk.ApplicationWindow))

    def test_cli_options_minimal_contract(self):
        names = [opt[0] for opt in CLI_OPTIONS]
        self.assertEqual(
            names, ["toggle", "smoke-test", "print-config", "quit", "version"]
        )
        shorts = {opt[0]: opt[1] for opt in CLI_OPTIONS}
        self.assertEqual(shorts["toggle"], "t")
        self.assertEqual(shorts["print-config"], "p")
        self.assertEqual(shorts["quit"], "q")
        self.assertEqual(shorts["version"], "v")


if __name__ == "__main__":
    unittest.main()
