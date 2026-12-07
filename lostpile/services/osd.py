"""Event-driven PipeWire/PulseAudio volume and sysfs backlight OSD watcher."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path

from gi.repository import Gio, GLib

_VOL_RE = re.compile(r"(\d+)%")


def parse_pactl_volume(volume_out: str, mute_out: str = "") -> tuple[int, bool] | None:
    """Parse ``pactl get-sink-volume`` and ``pactl get-sink-mute`` outputs."""
    matches = _VOL_RE.findall(volume_out or "")
    if not matches:
        return None
    vals = [int(v) for v in matches]
    percent = max(0, min(150, round(sum(vals) / len(vals))))
    muted = "yes" in (mute_out or "").lower()
    return percent, muted


def calc_brightness_percent(actual: int | str, maximum: int | str) -> int | None:
    """Convert raw sysfs backlight values to a clamped 0..100 percentage."""
    try:
        cur = int(str(actual).strip())
        hi = int(str(maximum).strip())
    except (TypeError, ValueError):
        return None
    if hi <= 0:
        return None
    return max(0, min(100, round((cur / hi) * 100)))


def _find_backlight_dir(root: Path = Path("/sys/class/backlight")) -> Path | None:
    if not root.is_dir():
        return None
    candidates = sorted(p for p in root.iterdir() if (p / "max_brightness").is_file())
    if not candidates:
        return None
    for p in candidates:
        if "amdgpu" in p.name or "intel" in p.name:
            return p
    return candidates[0]


class OsdService:
    """Listens to volume changes (pactl subscribe) and backlight changes (Gio.FileMonitor)."""

    def __init__(
        self,
        on_volume: Callable[[int, bool, bool], None],
        on_brightness: Callable[[int], None],
    ):
        """``on_volume(percent, muted, should_peek)`` and ``on_brightness(percent)``."""
        self._on_volume = on_volume
        self._on_brightness = on_brightness
        self._stopped = True
        self._gen = 0
        self._proc: subprocess.Popen[str] | None = None
        self._debounce_id = 0
        self._last_vol: tuple[int, bool] | None = None
        self._bl_dir: Path | None = None
        self._bl_monitor: Gio.FileMonitor | None = None
        self._bl_max = 0
        self._last_bl: int | None = None

    def start(self) -> None:
        if not self._stopped:
            return
        self._stopped = False
        self._gen += 1
        self._start_audio()
        self._start_backlight()

    def stop(self) -> None:
        self._stopped = True
        self._gen += 1
        if self._debounce_id:
            GLib.source_remove(self._debounce_id)
            self._debounce_id = 0
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
            except OSError:
                pass
        if self._bl_monitor is not None:
            self._bl_monitor.cancel()
            self._bl_monitor = None
        self._last_vol = None
        self._last_bl = None

    # -- audio --------------------------------------------------------------

    def toggle_mute(self) -> None:
        if not shutil.which("pactl"):
            return
        try:
            Gio.Subprocess.new(
                ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"],
                Gio.SubprocessFlags.NONE,
            )
        except GLib.Error:
            pass

    def adjust_volume(self, delta_percent: int) -> None:
        if not shutil.which("pactl") or delta_percent == 0:
            return
        sign = "+" if delta_percent > 0 else "-"
        step = f"{sign}{abs(int(delta_percent))}%"
        try:
            Gio.Subprocess.new(
                ["pactl", "set-sink-volume", "@DEFAULT_SINK@", step],
                Gio.SubprocessFlags.NONE,
            )
        except GLib.Error:
            pass

    def _start_audio(self) -> None:
        if not shutil.which("pactl"):
            return
        gen = self._gen
        # Seed baseline quietly in the background so startup never blocks the UI thread.
        self._poll_volume_async(gen, should_peek=False)
        threading.Thread(
            target=self._watch_pactl, args=(gen,), daemon=True, name="lostpile-osd"
        ).start()

    def _read_volume_sync(self) -> tuple[int, bool] | None:
        try:
            env = {**os.environ, "LC_ALL": "C"}
            v = subprocess.run(
                ["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
                capture_output=True,
                text=True,
                timeout=1.5,
                env=env,
            )
            m = subprocess.run(
                ["pactl", "get-sink-mute", "@DEFAULT_SINK@"],
                capture_output=True,
                text=True,
                timeout=1.5,
                env=env,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if v.returncode != 0:
            return None
        return parse_pactl_volume(v.stdout, m.stdout)

    def _watch_pactl(self, gen: int) -> None:
        try:
            proc = subprocess.Popen(
                ["pactl", "subscribe"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                env={**os.environ, "LC_ALL": "C"},
            )
        except OSError:
            return
        if self._stopped or gen != self._gen:
            try:
                proc.terminate()
            except OSError:
                pass
            return
        self._proc = proc
        if proc.stdout is None:
            return
        for line in proc.stdout:
            if self._stopped or gen != self._gen:
                break
            if "on sink" in line or "on server" in line:
                GLib.idle_add(self._schedule_volume_refresh, gen)
        try:
            proc.wait(timeout=1.0)
        except (OSError, subprocess.SubprocessError):
            pass

    def _schedule_volume_refresh(self, gen: int) -> bool:
        if self._stopped or gen != self._gen:
            return False
        if self._debounce_id:
            GLib.source_remove(self._debounce_id)
        self._debounce_id = GLib.timeout_add(35, self._emit_volume_change, gen)
        return False

    def _emit_volume_change(self, gen: int) -> bool:
        self._debounce_id = 0
        if self._stopped or gen != self._gen:
            return False
        self._poll_volume_async(gen, should_peek=True)
        return False

    def _poll_volume_async(self, gen: int, should_peek: bool) -> None:
        def _worker() -> None:
            cur = self._read_volume_sync()
            GLib.idle_add(self._apply_volume_result, cur, gen, should_peek)

        threading.Thread(
            target=_worker, daemon=True, name="lostpile-vol"
        ).start()

    def _apply_volume_result(
        self, cur: tuple[int, bool] | None, gen: int, should_peek: bool
    ) -> bool:
        if self._stopped or gen != self._gen or cur is None:
            return False
        if cur != self._last_vol:
            self._last_vol = cur
            self._on_volume(cur[0], cur[1], should_peek)
        return False

    # -- backlight ----------------------------------------------------------

    def _start_backlight(self) -> None:
        bl_dir = _find_backlight_dir()
        if bl_dir is None:
            return
        try:
            max_val = int((bl_dir / "max_brightness").read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return
        if max_val <= 0:
            return
        self._bl_dir = bl_dir
        self._bl_max = max_val
        self._last_bl = self._read_backlight_percent()

        target = bl_dir / "actual_brightness"
        if not target.is_file():
            target = bl_dir / "brightness"
        gfile = Gio.File.new_for_path(str(target))
        try:
            mon = gfile.monitor_file(Gio.FileMonitorFlags.NONE, None)
        except GLib.Error:
            return
        mon.connect("changed", self._on_backlight_file_changed)
        self._bl_monitor = mon

    def _read_backlight_percent(self) -> int | None:
        if self._bl_dir is None:
            return None
        for fname in ("actual_brightness", "brightness"):
            fp = self._bl_dir / fname
            if fp.is_file():
                try:
                    return calc_brightness_percent(
                        fp.read_text(encoding="utf-8"), self._bl_max
                    )
                except OSError:
                    return None
        return None

    def _on_backlight_file_changed(self, *_args) -> None:
        if self._stopped:
            return
        pct = self._read_backlight_percent()
        if pct is not None and pct != self._last_bl:
            self._last_bl = pct
            self._on_brightness(pct)
