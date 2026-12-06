import json
import os
import tempfile
import unittest
from unittest import mock

from ledgepill.services.cursor import CursorWatcher as DirectCursorWatcher
from ledgepill.services.desktop import CursorWatcher, DesktopService
from ledgepill.services.productivity import _stream_ollama_chat, _stream_openai_chat
from ledgepill.services.system_agent import SystemAgent
from ledgepill.services.system_tools import build_tool_schemas, read_uptime_and_load
from ledgepill.ui.panels import AiDevPanel, CameraMirror, ConnectivityPanel
from ledgepill.ui.theme import build_island_css


class ThemeCssTest(unittest.TestCase):
    def test_build_island_css_sanitizes_font_and_clamps_opacity(self):
        with tempfile.NamedTemporaryFile("w", suffix=".css", delete=False) as f:
            f.write(".island { color: #fff; }\n")
            css_path = f.name
        try:
            css = build_island_css(
                css_path, "#112233", raw_opacity=0.1, custom_font='Inter"\\{};\n'
            )
            self.assertIn("@define-color accent #112233;", css)
            self.assertIn("@define-color island_bg rgba(12, 12, 14, 0.3);", css)
            self.assertIn('.island, .island * { font-family: "Inter"; }', css)
            self.assertIn(".island.theme-liquid-glass", css)

            bad_accent_css = build_island_css(css_path, "#112233;} *{color:red}")
            self.assertNotIn("color:red}", bad_accent_css)

            fallback_css = build_island_css(css_path, "#ff9f0a", raw_opacity="bad")
            self.assertIn("rgba(12, 12, 14, 1.0)", fallback_css)
        finally:
            os.unlink(css_path)


class RefactorStructureTest(unittest.TestCase):
    def test_cursor_watcher_reexported_from_desktop(self):
        self.assertIs(CursorWatcher, DirectCursorWatcher)
        self.assertIsNotNone(DesktopService)

    def test_panel_exports_present(self):
        for cls in (AiDevPanel, CameraMirror, ConnectivityPanel):
            self.assertIsNotNone(cls)

    def test_system_tools_schema_filtering_and_uptime(self):
        schemas = build_tool_schemas({"get_system_snapshot": True, "set_wifi": False})
        names = [item["function"]["name"] for item in schemas]
        self.assertEqual(names, ["get_system_snapshot"])
        uptime_s, load = read_uptime_and_load()
        self.assertIsInstance(uptime_s, float)
        self.assertIsInstance(load, list)

    def test_system_agent_media_and_timer_tools(self):
        media = mock.MagicMock()
        media.active = mock.MagicMock()
        ui_calls = []
        agent = SystemAgent(
            {"ai_system_control": True},
            media=media,
            on_ui_action=lambda k, a: ui_calls.append((k, a)) or {"ok": True},
        )
        res = agent.execute_tool("media_control", {"action": "next"})
        self.assertTrue(res["ok"])
        media.next.assert_called_once()

        bad = agent.execute_tool("media_control", {"action": "rewind"})
        self.assertFalse(bad["ok"])

        t_res = agent.execute_tool("control_timer", {"action": "start"})
        self.assertTrue(t_res["ok"])
        self.assertEqual(ui_calls, [("timer", {"action": "start"})])


class StreamingHelpersTest(unittest.TestCase):
    def test_stream_ollama_and_openai_chat(self):
        ollama_lines = [
            json.dumps({"message": {"content": "<think>plan</think>Hi "}}).encode()
            + b"\n",
            json.dumps(
                {
                    "message": {"content": "there"},
                    "done": True,
                    "eval_count": 4,
                    "eval_duration": 2_000_000_000,
                }
            ).encode()
            + b"\n",
        ]

        class FakeResp:
            def __init__(self, lines):
                self._lines = lines

            def __iter__(self):
                return iter(self._lines)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with mock.patch("urllib.request.urlopen", return_value=FakeResp(ollama_lines)):
            text, stats = _stream_ollama_chat("http://127.0.0.1:11434/api/chat", {})
        self.assertEqual(text, "Hi there")
        self.assertAlmostEqual(stats["tok_s"], 2.0)

        openai_lines = [
            b'data: {"choices": [{"delta": {"content": "Hello"}}]}\n',
            b'data: {"choices": [{"delta": {"content": " world"}}], "stats": {"tokens_per_second": 12.5}, "usage": {"completion_tokens": 2}}\n',
            b"data: [DONE]\n",
        ]
        with mock.patch("urllib.request.urlopen", return_value=FakeResp(openai_lines)):
            text2, stats2 = _stream_openai_chat(
                "http://127.0.0.1:1234/v1/chat/completions", {}
            )
        self.assertEqual(text2, "Hello world")
        self.assertEqual(stats2["tok_s"], 12.5)
        self.assertEqual(stats2["eval_count"], 2)


class ServiceLifecycleRegressionTest(unittest.TestCase):
    def test_cava_ignores_exit_of_stale_process(self):
        from ledgepill.services.cava import CavaService

        svc = CavaService()
        old_proc = mock.MagicMock()
        new_proc = mock.MagicMock()
        svc.available = True
        svc._proc = new_proc
        stopped_events = []
        svc.connect("stopped", lambda *_: stopped_events.append(True))
        svc._on_exit(old_proc, None)
        self.assertTrue(svc.available)
        self.assertIs(svc._proc, new_proc)
        self.assertEqual(stopped_events, [])

    def test_weather_stale_gen_does_not_clear_new_busy(self):
        from ledgepill.services.weather import WeatherService

        svc = WeatherService("Paris")
        svc._busy = True
        svc._gen = 2
        with mock.patch("gi.repository.GLib.idle_add", side_effect=lambda fn: fn()):
            with mock.patch.object(
                WeatherService, "_fetch_open_meteo", return_value=("20°", "Clear", "icon", [], "Paris")
            ):
                svc._fetch("London", gen=1)
        self.assertTrue(svc._busy)
        self.assertEqual(svc.temp, "")

    def test_productivity_handles_empty_choices_index_error(self):
        from ledgepill.services.productivity import ProductivityService

        svc = ProductivityService({"ai_provider": "openrouter", "ai_api_key": "k"})
        svc._ai_busy = True
        with mock.patch("ledgepill.services.productivity._post_json", return_value={"choices": []}):
            with mock.patch("gi.repository.GLib.idle_add", side_effect=lambda fn, *a: fn(*a)):
                svc._ai_worker("openrouter", "m", "k", "hi", gen=svc._ai_gen)
        self.assertFalse(svc._ai_busy)

    def test_lyrics_cache_is_bounded(self):
        from ledgepill.services.lyrics import LyricsService

        svc = LyricsService()
        for i in range(210):
            svc._cache[(f"A{i}", f"T{i}")] = ([], [])
        with mock.patch("gi.repository.GLib.idle_add", side_effect=lambda fn: fn()):
            with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
                svc._fetch(("Last", "Song"), "Last", "Song", "", 10)
        self.assertLessEqual(len(svc._cache), 200)


if __name__ == "__main__":
    unittest.main()
