import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lostpile.core import config


class ConfigTest(unittest.TestCase):
    def test_xdg_paths_use_lost_pile_slug(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with mock.patch.dict(
                os.environ,
                {
                    "XDG_CONFIG_HOME": str(base / "cfg"),
                    "XDG_CACHE_HOME": str(base / "cache"),
                    "XDG_DATA_HOME": str(base / "data"),
                },
            ):
                self.assertEqual(config.config_dir(), base / "cfg" / "lost-pile")
                self.assertEqual(
                    config.config_path(), base / "cfg" / "lost-pile" / "config.json"
                )
                self.assertEqual(config.cache_dir(), base / "cache" / "lost-pile")
                self.assertEqual(config.data_dir(), base / "data" / "lost-pile")

    def test_load_missing_or_invalid_returns_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertEqual(config.load(base / "does-not-exist.json"), config.DEFAULTS)

            corrupt = base / "corrupt.json"
            corrupt.write_text("{not valid json", encoding="utf-8")
            self.assertEqual(config.load(corrupt), config.DEFAULTS)

            non_dict = base / "list.json"
            non_dict.write_text('["not", "a", "dict"]', encoding="utf-8")
            self.assertEqual(config.load(non_dict), config.DEFAULTS)

    def test_normalize_sanitizes_types_bounds_and_colors(self):
        out = config.normalize(
            {
                "margin_top": 999,
                "overlap_panel": "false",
                "layer": "bottom",
                "shape": "triangle",
                "monitor": 123,
                "theme": "paper",
                "opacity": float("nan"),
                "clock_24h": 0,
                "accent_mode": "neon",
                "accent": "#AAFF00; background: red",
                "peek_seconds": 99.0,
                "dnd": "yes",
                "modules": {
                    "media": False,
                    "osd": "false",
                    "pile": False,
                    "unknown": False,
                },
            }
        )
        self.assertEqual(out["margin_top"], 200)
        self.assertIs(out["overlap_panel"], True)
        self.assertEqual(out["layer"], "top")
        self.assertEqual(out["shape"], "squircle")
        self.assertEqual(out["monitor"], "")
        self.assertEqual(out["theme"], "liquid-glass")
        self.assertEqual(out["opacity"], config.DEFAULTS["opacity"])
        self.assertIs(out["clock_24h"], True)
        self.assertEqual(out["accent_mode"], "auto")
        self.assertEqual(out["accent"], config.DEFAULTS["accent"])
        self.assertEqual(out["peek_seconds"], 8.0)
        self.assertIs(out["dnd"], False)
        self.assertIs(out["modules"]["media"], False)
        self.assertIs(out["modules"]["osd"], True)
        self.assertIs(out["modules"]["eyes"], True)
        self.assertNotIn("pile", out["modules"])
        self.assertNotIn("unknown", out["modules"])

        bool_clamped = config.normalize(
            {"margin_top": True, "opacity": False, "peek_seconds": True}
        )
        self.assertEqual(bool_clamped["margin_top"], config.DEFAULTS["margin_top"])
        self.assertEqual(bool_clamped["opacity"], config.DEFAULTS["opacity"])
        self.assertEqual(bool_clamped["peek_seconds"], config.DEFAULTS["peek_seconds"])

        valid = config.normalize(
            {
                "margin_top": -10,
                "layer": "overlay",
                "shape": "notch",
                "monitor": " DP-1 ",
                "opacity": 0.1,
                "clock_24h": False,
                "accent": "#ABCDEF",
                "peek_seconds": 0.1,
                "dnd": True,
            }
        )
        self.assertEqual(valid["margin_top"], 0)
        self.assertEqual(valid["layer"], "overlay")
        self.assertEqual(valid["shape"], "notch")
        self.assertEqual(valid["monitor"], "DP-1")
        self.assertEqual(valid["opacity"], 0.3)
        self.assertIs(valid["clock_24h"], False)
        self.assertEqual(valid["accent"], "#abcdef")
        self.assertEqual(valid["peek_seconds"], 0.8)
        self.assertIs(valid["dnd"], True)

    def test_save_writes_normalized_atomic_owner_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_dir = Path(tmp) / "lost-pile-cfg"
            target_file = target_dir / "config.json"

            written = config.save(
                {
                    "margin_top": 12,
                    "layer": "overlay",
                    "accent": "#112233",
                    "dnd": True,
                },
                target_file,
            )
            self.assertEqual(written, target_file)
            self.assertEqual(stat.S_IMODE(os.stat(target_dir).st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(os.stat(target_file).st_mode), 0o600)

            loaded = json.loads(target_file.read_text(encoding="utf-8"))
            self.assertEqual(loaded["margin_top"], 12)
            self.assertEqual(loaded["layer"], "overlay")
            self.assertEqual(loaded["accent"], "#112233")
            self.assertIs(loaded["dnd"], True)
            self.assertEqual(config.load(target_file), loaded)


if __name__ == "__main__":
    unittest.main()
