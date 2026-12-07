"""Configuration storage and validation for LostPile (Linux XDG paths)."""

from __future__ import annotations

import copy
import json
import math
import os
import re
from pathlib import Path

from lostpile import CLI_NAME

VALID_LAYERS = ("top", "overlay")
VALID_SHAPES = ("pill", "notch", "squircle", "slim")
VALID_THEMES = ("liquid-glass", "obsidian", "frosted", "midnight")
VALID_ACCENT_MODES = ("auto", "artwork", "system", "manual")
VALID_MODULES = ("media", "battery", "osd", "notifications", "eyes")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULTS: dict = {
    "margin_top": 0,
    "overlap_panel": True,
    "layer": "top",
    "shape": "squircle",
    "monitor": "",
    "theme": "liquid-glass",
    "opacity": 0.96,
    "clock_24h": True,
    "accent_mode": "auto",
    "accent": "#ff9f0a",
    "peek_seconds": 2.4,
    "dnd": False,
    "modules": {
        "media": True,
        "battery": True,
        "osd": True,
        "notifications": True,
        "eyes": True,
    },
}


def _xdg_dir(env_var: str, fallback_rel: str) -> Path:
    base = os.environ.get(env_var, "").strip()
    root = Path(base).expanduser() if base else Path.home() / fallback_rel
    return root / CLI_NAME


def config_dir() -> Path:
    """Return the XDG config directory for LostPile."""
    return _xdg_dir("XDG_CONFIG_HOME", ".config")


def config_path() -> Path:
    """Return the active config JSON file path."""
    return config_dir() / "config.json"


def cache_dir() -> Path:
    """Return the XDG cache directory for LostPile."""
    return _xdg_dir("XDG_CACHE_HOME", ".cache")


def data_dir() -> Path:
    """Return the XDG data directory for LostPile."""
    return _xdg_dir("XDG_DATA_HOME", ".local/share")


def _clamp_int(val, default: int, lo: int, hi: int) -> int:
    if isinstance(val, bool):
        return default
    try:
        parsed = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, parsed))


def _clamp_float(val, default: float, lo: float, hi: float) -> float:
    if isinstance(val, bool):
        return default
    try:
        parsed = float(val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(parsed):
        return default
    return max(lo, min(hi, parsed))


def _as_bool(val, default: bool) -> bool:
    return val if isinstance(val, bool) else default


def normalize_hex_color(val, default: str = "#ff9f0a") -> str:
    """Validate and lowercase a strict ``#RRGGBB`` color string."""
    if isinstance(val, str):
        candidate = val.strip()
        if _HEX_COLOR_RE.fullmatch(candidate):
            return candidate.lower()
    return default


def normalize(raw: dict | object) -> dict:
    """Return a clean, schema-validated copy of ``raw`` merged over defaults."""
    out = copy.deepcopy(DEFAULTS)
    if not isinstance(raw, dict):
        return out

    out["margin_top"] = _clamp_int(
        raw.get("margin_top"), DEFAULTS["margin_top"], 0, 200
    )
    out["overlap_panel"] = _as_bool(raw.get("overlap_panel"), DEFAULTS["overlap_panel"])

    layer = raw.get("layer")
    out["layer"] = layer if layer in VALID_LAYERS else DEFAULTS["layer"]

    shape = raw.get("shape")
    out["shape"] = shape if shape in VALID_SHAPES else DEFAULTS["shape"]

    monitor = raw.get("monitor")
    out["monitor"] = monitor.strip()[:64] if isinstance(monitor, str) else ""

    theme = raw.get("theme")
    out["theme"] = theme if theme in VALID_THEMES else DEFAULTS["theme"]

    out["opacity"] = round(
        _clamp_float(raw.get("opacity"), DEFAULTS["opacity"], 0.3, 1.0), 3
    )
    out["clock_24h"] = _as_bool(raw.get("clock_24h"), DEFAULTS["clock_24h"])

    accent_mode = raw.get("accent_mode")
    out["accent_mode"] = (
        accent_mode if accent_mode in VALID_ACCENT_MODES else DEFAULTS["accent_mode"]
    )
    out["accent"] = normalize_hex_color(raw.get("accent"), DEFAULTS["accent"])
    out["peek_seconds"] = round(
        _clamp_float(raw.get("peek_seconds"), DEFAULTS["peek_seconds"], 0.8, 8.0), 1
    )
    out["dnd"] = _as_bool(raw.get("dnd"), DEFAULTS["dnd"])

    raw_modules = raw.get("modules")
    if isinstance(raw_modules, dict):
        for key in VALID_MODULES:
            out["modules"][key] = _as_bool(
                raw_modules.get(key), DEFAULTS["modules"][key]
            )
    return out


def load(path: Path | str | None = None) -> dict:
    """Load and normalize config from JSON; fall back cleanly to defaults."""
    target = Path(path) if path is not None else config_path()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULTS)
    return normalize(raw)


def save(cfg: dict | object, path: Path | str | None = None) -> Path:
    """Atomically write normalized configuration with owner-only permissions."""
    target = Path(path) if path is not None else config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(target.parent, 0o700)
    except OSError:
        pass

    clean = normalize(cfg)
    tmp = target.with_name(f".{target.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(clean, handle, indent=2)
            handle.write("\n")
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    os.replace(tmp, target)
    return target
