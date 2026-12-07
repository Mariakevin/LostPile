"""Regression tests covering edge-case bug fixes across Qt Quick UI, services, and CLI."""

import http.client
import os
import time
import types
import unittest
from unittest import mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from gi.repository import Gio, GLib
from PySide6 import QtGui

from lostpile.app import LostPileApp, _has_version_flag
from lostpile.core import config
from lostpile.core.peek_queue import PeekEvent
from lostpile.services.accent import AccentService
from lostpile.services.mpris import MprisService, TrackState, _has_valid_track_id, _remember
from lostpile.services.notify import NotifyService
from lostpile.services.osd import OsdService
from lostpile.services.power import PowerService
from lostpile.ui.bridge import IslandController
from lostpile.ui.settings import SettingsController


def _ensure_qt_app() -> QtGui.QGuiApplication:
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class ControllerAndWindowRegressionsTest(unittest.TestCase):
    def setUp(self):
        _ensure_qt_app()

    def test_set_track_resets_pos_when_browser_reuses_empty_or_notrack_id(self):
        ctrl = IslandController(config.normalize({}))
        t1 = TrackState(
            bus_name="org.mpris.MediaPlayer2.firefox",
            title="Video A",
            track_id="/org/mpris/MediaPlayer2/TrackList/NoTrack",
            length_us=120_000_000,
            can_seek=True,
            playing=True,
        )
        t2 = TrackState(
            bus_name="org.mpris.MediaPlayer2.firefox",
            title="Video B",
            track_id="/org/mpris/MediaPlayer2/TrackList/NoTrack",
            length_us=240_000_000,
            can_seek=True,
            playing=True,
        )
        ctrl.set_track(t1)
        ctrl._pos_us = 45_000_000
        # Same track play/pause toggle preserves _pos_us
        ctrl.set_track(TrackState(**{**t1.__dict__, "playing": False}))
        self.assertEqual(ctrl._pos_us, 45_000_000)

        # Next YouTube video with reused NoTrack id resets _pos_us
        ctrl.set_track(t2)
        self.assertEqual(ctrl._pos_us, 0)
        ctrl.shutdown()

    def test_scrubber_debounce_grace_and_browser_seek(self):
        seeks: list[tuple[str, int, int]] = []
        ctrl = IslandController(
            config.normalize({}),
            on_seek=lambda tid, target, base: seeks.append((tid, target, base)),
        )
        track = TrackState(
            bus_name="b",
            title="YouTube",
            track_id="",
            length_us=100_000_000,
            can_seek=True,
            playing=True,
        )
        ctrl.set_track(track)
        ctrl._pos_us = 10_000_000

        ctrl.scrubTo(40_000_000)
        ctrl.scrubTo(55_000_000)
        self.assertTrue(ctrl._seek_timer.isActive())

        # Stale position poll must not overwrite pending scrub
        ctrl._on_pos_result(12_000_000)
        self.assertEqual(ctrl._pos_us, 55_000_000)

        ctrl._seek_timer.stop()
        ctrl._flush_seek()
        self.assertEqual(seeks, [("", 55_000_000, 10_000_000)])

        # Within grace window poll is ignored; after expiry poll updates _pos_us
        ctrl._on_pos_result(12_000_000)
        self.assertEqual(ctrl._pos_us, 55_000_000)
        ctrl._seek_grace_until = time.monotonic() - 1.0
        ctrl._on_pos_result(57_000_000)
        self.assertEqual(ctrl._pos_us, 57_000_000)
        ctrl.shutdown()

    def test_apply_config_clears_media_and_global_cursor_suppresses_local_motion(self):
        eye_states: list[bool] = []
        ctrl = IslandController(
            config.normalize({}), on_eyes_active=eye_states.append
        )
        ctrl.onVisibilityChanged(True)
        self.assertEqual(eye_states[-1], True)

        # Enter sleep and verify stationary jitter does not wake, real motion wakes
        ctrl._enter_sleep()
        self.assertTrue(ctrl.eyesSleeping)
        ctrl._move_eyes(0.0005, 0.0005)
        self.assertTrue(ctrl.eyesSleeping)
        ctrl.set_global_cursor(0.6, -0.4)
        self.assertFalse(ctrl.eyesSleeping)
        self.assertAlmostEqual(ctrl.eyesGazeX, 0.6)

        # Global cursor active suppresses local QML hover gaze updates
        ctrl.set_global_cursor_active(True)
        ctrl.onPointerMotion(-0.8, 0.2)
        self.assertAlmostEqual(ctrl.eyesGazeX, 0.6)
        ctrl.set_global_cursor_active(False)
        ctrl.onPointerMotion(-0.8, 0.2)
        self.assertAlmostEqual(ctrl.eyesGazeX, -0.8)

        # Disabling media module clears track cleanly
        ctrl.set_track(TrackState(bus_name="b", title="Song", length_us=60_000_000))
        ctrl._pos_us = 25_000_000
        ctrl.apply_config(config.normalize({"modules": {"media": False, "notifications": False}}))
        self.assertFalse(ctrl.hasTrack)
        self.assertEqual(ctrl._pos_us, 0)

        # Dismissing peek with clearQueue=True drops queued peeks
        ctrl.push_peek(PeekEvent(key="a", icon="b", title="Low", priority=10))
        ctrl.push_peek(PeekEvent(key="c", icon="d", title="High", priority=90))
        self.assertEqual(ctrl.mode, "peek")
        ctrl.dismissPeek(True)
        self.assertEqual(ctrl.mode, "pill")

        # Zero default top margin and notch forces 0px top margin
        self.assertEqual(config.DEFAULTS["margin_top"], 0)
        ctrl.apply_config(config.normalize({"shape": "notch", "margin_top": 24}))
        self.assertEqual(ctrl.marginTop, 0)
        ctrl.apply_config(config.normalize({"shape": "squircle", "margin_top": 10}))
        self.assertEqual(ctrl.marginTop, 10)
        ctrl.shutdown()


class ServiceAndCliRegressionsTest(unittest.TestCase):
    def setUp(self):
        _ensure_qt_app()

    def test_mpris_seek_fallback_art_http_exception_and_cache_cap(self):
        self.assertTrue(_has_valid_track_id("/org/mpris/MediaPlayer2/Track/1"))
        self.assertFalse(_has_valid_track_id("/org/mpris/MediaPlayer2/TrackList/NoTrack"))
        self.assertFalse(_has_valid_track_id(""))

        calls = []
        svc = MprisService(lambda _t: None)
        svc._stopped = False
        svc._active_name = "org.mpris.MediaPlayer2.firefox"
        svc._bus = types.SimpleNamespace(call=lambda *a: calls.append(a))

        svc.seek_to("/org/mpris/MediaPlayer2/Track/1", 50_000_000, 10_000_000)
        self.assertEqual(calls[-1][3], "SetPosition")
        self.assertEqual(calls[-1][4].unpack(), ("/org/mpris/MediaPlayer2/Track/1", 50_000_000))

        svc.seek_to("/org/mpris/MediaPlayer2/TrackList/NoTrack", 50_000_000, 10_000_000)
        self.assertEqual(calls[-1][3], "Seek")
        self.assertEqual(calls[-1][4].unpack(), (40_000_000,))

        svc._art_cache["https://art.example/gone.png"] = "/nonexistent/deleted.img"
        scheduled = []

        class _ImmediateThread:
            def __init__(self, target, daemon=True, name=""):
                self._target = target

            def start(self):
                self._target()

        with mock.patch("lostpile.services.mpris._is_public_http_host", return_value=True), mock.patch(
            "lostpile.services.mpris._ART_OPENER.open",
            side_effect=http.client.IncompleteRead(b""),
        ), mock.patch(
            "lostpile.services.mpris.threading.Thread", _ImmediateThread
        ), mock.patch(
            "lostpile.services.mpris.GLib.idle_add",
            side_effect=lambda cb, *a: scheduled.append((cb, a)) or 1,
        ):
            res = svc._resolve_art("https://art.example/gone.png")

        self.assertEqual(res, "")
        self.assertNotIn("https://art.example/gone.png", svc._art_cache)
        self.assertEqual(len(scheduled), 1)
        cb, args = scheduled[0]
        cb(*args)
        self.assertNotIn("https://art.example/gone.png", svc._art_inflight)

        cache: dict[str, str] = {}
        for idx in range(6):
            _remember(cache, f"k{idx}", f"v{idx}", limit=3)
        self.assertEqual(list(cache.keys()), ["k3", "k4", "k5"])

    def test_power_notify_osd_and_accent_edge_cases(self):
        power_events = []
        pwr = PowerService(lambda p, c, peek: power_events.append((p, c, peek)))
        pwr._apply({"IsPresent": True, "Percentage": 70.0, "State": 2}, initial=True)
        pwr._apply({"IsPresent": False}, initial=False)
        pwr._apply({"Percentage": 0.0}, initial=False)
        self.assertEqual(power_events, [(70.0, False, False), (-1.0, False, False)])
        pwr.stop()
        self.assertFalse(pwr._present)
        self.assertEqual(pwr._percent, -1.0)

        delivered = []
        nsvc = NotifyService(lambda a, s, b: delivered.append((a, s, b)))
        nsvc._stopped = False
        nsvc._gen = 2
        bad_msg = types.SimpleNamespace(
            get_message_type=lambda: Gio.DBusMessageType.METHOD_CALL,
            get_interface=lambda: "org.freedesktop.Notifications",
            get_member=lambda: "Notify",
            get_body=lambda: types.SimpleNamespace(unpack=lambda: (_ for _ in ()).throw(ValueError("bad"))),
        )
        self.assertIs(nsvc._on_bus_message(None, bad_msg, True), bad_msg)
        nsvc._deliver("App", "Hi", "Body", gen=1)
        self.assertEqual(delivered, [])
        nsvc._deliver("App", "Hi", "Body", gen=2)
        self.assertEqual(delivered, [("App", "Hi", "Body")])

        accents = []
        asvc = AccentService(accents.append)
        asvc._stopped = False
        asvc._system_accent = "#ff0000"
        params = GLib.Variant(
            "(ssv)",
            ("org.freedesktop.appearance", "accent-color", GLib.Variant("(ddd)", (-1.0, -1.0, -1.0))),
        )
        with mock.patch("lostpile.services.accent.read_kdeglobals_accent", return_value="#3daee9"):
            asvc._on_setting_changed(None, "", "", "", "", params)
        self.assertEqual(accents, ["#3daee9"])
        asvc._on_setting_changed(
            None, "", "", "", "", types.SimpleNamespace(unpack=lambda: ("bad",))
        )

        vols = []
        osd = OsdService(lambda p, m, pk: vols.append((p, m, pk)), lambda _b: None)
        osd._stopped = False
        osd._apply_volume_result((50, False), osd._gen + 1, True)
        self.assertEqual(vols, [])

    def test_settings_sync_external_config_cli_version_and_toggle(self):
        applied = []
        ctrl = SettingsController({"dnd": False}, on_apply=applied.append)
        ctrl.sync_external_config({"dnd": True})
        self.assertTrue(ctrl.dnd)
        self.assertEqual(applied, [])

        self.assertTrue(_has_version_flag(["-v"]))
        self.assertTrue(_has_version_flag(["--version"]))
        self.assertTrue(_has_version_flag(["--notify=hi", "-v"]))
        self.assertFalse(_has_version_flag(["--notify", "-v"]))
        self.assertFalse(_has_version_flag(["-n", "--version"]))
        self.assertFalse(_has_version_flag(["--", "--version"]))

        created = []
        win_states = []

        class _FakeSettingsWin:
            def __init__(self, engine, cfg, on_apply=None, on_closed=None, active_accent=None):
                self.closed = False
                self.presented = 0
                created.append(self)

            def present(self) -> None:
                self.presented += 1

            def close(self) -> None:
                self.closed = True

        app_stub = types.SimpleNamespace(
            cfg={"dnd": False},
            settings_win=None,
            _resolved_accent="#ff9f0a",
            _ensure_engine=lambda: None,
            window=types.SimpleNamespace(set_settings_open=win_states.append),
            _apply_settings=lambda _c: None,
            _on_settings_closed=lambda: None,
        )

        with mock.patch("lostpile.ui.settings.SettingsWindow", _FakeSettingsWin):
            LostPileApp.open_settings(app_stub)
            self.assertIsNotNone(app_stub.settings_win)
            first = created[-1]
            self.assertEqual(first.presented, 1)

            LostPileApp.open_settings(app_stub)
            self.assertTrue(first.closed)
            self.assertIsNone(app_stub.settings_win)

            LostPileApp.open_settings(app_stub)
            self.assertEqual(len(created), 2)
            self.assertIs(app_stub.settings_win, created[-1])
        self.assertEqual(win_states, [True, False, True])


if __name__ == "__main__":
    unittest.main()
