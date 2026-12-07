import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gi

gi.require_version("GdkPixbuf", "2.0")

from gi.repository import GdkPixbuf

from lostpile.services.accent import (
    extract_artwork_accent,
    parse_kdeglobals_accent,
    parse_portal_accent,
    score_and_pick_accent,
)
from lostpile.services.cursor import (
    _KdeCursorBridge,
    normalize_cursor,
    parse_hypr_cursor,
    parse_pair,
    parse_sway_cursor,
    parse_xdotool_shell,
)
from lostpile.services.mpris import (
    MprisService,
    _is_public_http_host,
    elect_player,
    parse_mpris_metadata,
    parse_track_timing,
)
from lostpile.services.notify import parse_notify_payload
from lostpile.services.osd import (
    OsdService,
    _find_backlight_dir,
    calc_brightness_percent,
    parse_pactl_volume,
)
from lostpile.services.power import PowerService, parse_upower_props


class AccentHelpersTest(unittest.TestCase):
    def test_score_and_pick_accent_prefers_vivid_color_over_gray_black(self):
        samples = [(10, 10, 10)] * 40 + [(245, 245, 245)] * 20 + [(30, 144, 255)] * 12
        picked = score_and_pick_accent(samples)
        self.assertIsNotNone(picked)
        # Expect bright blue range (#... with blue channel dominant)
        self.assertGreater(int(picked[5:7], 16), int(picked[1:3], 16))

    def test_extract_artwork_accent_from_real_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / "cover.png"
            pix = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 16, 16)
            pix.fill(0xE83E8CFF)  # vivid magenta/pink RGBA
            pix.savev(str(img_path), "png", [], [])

            picked = extract_artwork_accent(str(img_path))
            self.assertIsNotNone(picked)
            self.assertGreater(int(picked[1:3], 16), int(picked[3:5], 16))

    def test_parse_portal_and_kdeglobals_accent(self):
        self.assertRegex(parse_portal_accent((0.24, 0.68, 0.91)), r"^#[0-9a-f]{6}$")
        self.assertIsNone(parse_portal_accent((-1.0, -1.0, -1.0)))
        self.assertIsNone(parse_portal_accent("bad"))

        kde_cfg = """
[General]
ColorScheme=BreezeDark

[Colors:Selection]
BackgroundNormal=61,174,233
"""
        parsed = parse_kdeglobals_accent(kde_cfg)
        self.assertIsNotNone(parsed)
        self.assertGreater(int(parsed[5:7], 16), int(parsed[1:3], 16))


class MprisHelpersTest(unittest.TestCase):
    def test_parse_metadata_and_elect_player(self):
        title, artist, album, art = parse_mpris_metadata(
            {
                "xesam:title": "Night Drive",
                "xesam:artist": ["Artist A", "Artist B"],
                "xesam:album": "Album X",
                "mpris:artUrl": "file:///tmp/art.png",
            }
        )
        self.assertEqual(title, "Night Drive")
        self.assertEqual(artist, "Artist A, Artist B")
        self.assertEqual(album, "Album X")
        self.assertEqual(art, "file:///tmp/art.png")
        self.assertEqual(
            parse_track_timing({"mpris:length": 185000000, "mpris:trackid": "/org/t/1"}),
            (185000000, "/org/t/1"),
        )

        players = {
            "org.mpris.MediaPlayer2.firefox": {"status": "Paused", "title": "Podcast"},
            "org.mpris.MediaPlayer2.spotify": {"status": "Playing", "title": "Track"},
            "org.mpris.MediaPlayer2.mpv": {"status": "Stopped", "title": ""},
        }
        elected = elect_player(players)
        self.assertIsNotNone(elected)
        self.assertEqual(elected[0], "org.mpris.MediaPlayer2.spotify")

    def test_rejects_local_and_private_art_hosts(self):
        self.assertFalse(_is_public_http_host("http://127.0.0.1/cover.png"))
        self.assertFalse(_is_public_http_host("http://localhost/cover.png"))
        self.assertFalse(_is_public_http_host("ftp://example.com/a.png"))
        with mock.patch(
            "lostpile.services.mpris.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("192.168.1.50", 0))],
        ):
            self.assertFalse(_is_public_http_host("https://art.example/cover.png"))

    def test_stopped_service_ignores_stale_art_callback(self):
        emitted = []
        svc = MprisService(emitted.append)
        svc._stopped = True
        self.assertFalse(svc._finish_art("https://x/a.png", "/tmp/a.png", svc._gen))
        self.assertEqual(emitted, [])


class PowerServiceTest(unittest.TestCase):
    def test_parse_upower_and_peek_transitions(self):
        self.assertEqual(
            parse_upower_props({"IsPresent": True, "Percentage": 78.4, "State": 1}),
            (78.4, True, True),
        )
        events = []
        svc = PowerService(lambda p, c, peek: events.append((p, c, peek)))
        svc._apply({"IsPresent": True, "Percentage": 50.0, "State": 2}, initial=True)
        svc._apply({"Percentage": 49.0, "State": 2}, initial=False)
        svc._apply({"Percentage": 49.0, "State": 1}, initial=False)
        svc._apply({"Percentage": 18.0, "State": 2}, initial=False)
        svc._apply({"Percentage": 15.0, "State": 2}, initial=False)  # already warned low

        self.assertEqual(
            events,
            [
                (50.0, False, False),
                (49.0, False, False),
                (49.0, True, True),
                (18.0, False, True),
                (15.0, False, False),
            ],
        )


class OsdAndNotifyParsersTest(unittest.TestCase):
    def test_pactl_volume_and_backlight_parsing(self):
        vol_out = "Volume: front-left: 42000 /  64% / -11.5 dB,   front-right: 43200 /  66% / -11.0 dB"
        self.assertEqual(parse_pactl_volume(vol_out, "Mute: no\n"), (65, False))
        self.assertEqual(parse_pactl_volume(vol_out, "Mute: yes\n"), (65, True))
        self.assertIsNone(parse_pactl_volume("bad"))

        seen = []
        osd = OsdService(lambda p, m, peek: seen.append((p, m, peek)), lambda _b: None)
        osd._stopped = False
        osd._last_vol = (40, False)
        osd._apply_volume_result((65, True), osd._gen, True)
        self.assertEqual(seen, [(65, True, True)])
        osd.stop()
        self.assertIsNone(osd._last_vol)
        self.assertIsNone(osd._last_bl)

        self.assertEqual(calc_brightness_percent("250\n", "500\n"), 50)
        self.assertIsNone(calc_brightness_percent("10", "0"))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "acpi_video0").mkdir()
            (root / "acpi_video0" / "max_brightness").write_text("100", encoding="utf-8")
            (root / "amdgpu_bl1").mkdir()
            (root / "amdgpu_bl1" / "max_brightness").write_text("255", encoding="utf-8")
            self.assertEqual(_find_backlight_dir(root), root / "amdgpu_bl1")

    def test_notify_payload_filtering(self):
        self.assertEqual(
            parse_notify_payload(("Firefox", 0, "", "Download complete", "archive.tar.gz")),
            ("Firefox", "Download complete", "archive.tar.gz"),
        )
        self.assertIsNone(parse_notify_payload(("LostPile", 0, "", "Self", "Ignore")))
        self.assertIsNone(parse_notify_payload(("App", 0, "", "", "")))


class CursorHelpersTest(unittest.TestCase):
    def test_parsers_and_normalized_gaze(self):
        self.assertEqual(parse_pair("120, 450"), (120.0, 450.0))
        self.assertIsNone(parse_pair("bad"))
        self.assertEqual(parse_hypr_cursor('{"x": 500, "y": 240}'), (500.0, 240.0))
        self.assertEqual(
            parse_sway_cursor('[{"cursor": {"x": 320, "y": 110}}]'),
            (320.0, 110.0),
        )
        self.assertEqual(parse_xdotool_shell("X=800\nY=600\n"), (800.0, 600.0))

        # Top-center pill on 1920x1080 screen
        self.assertAlmostEqual(
            normalize_cursor(960, 24, 0, 0, 1920, 1080, 6)[0], 0.0, places=3
        )
        self.assertEqual(normalize_cursor(-500, 2000, 0, 0, 1920, 1080, 6)[0], -1.0)
        self.assertEqual(normalize_cursor(5000, 2000, 0, 0, 1920, 1080, 6), (1.0, 1.0))

        js = _KdeCursorBridge.build_js(":1.42")
        self.assertIn("workspace.cursorPosChanged", js)
        self.assertIn("io.github.lostpile.LostPile.Cursor", js)


if __name__ == "__main__":
    unittest.main()
