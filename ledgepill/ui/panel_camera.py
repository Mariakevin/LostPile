"""Pre-call webcam mirror popover using v4l2 + ffmpeg on demand."""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import threading

from gi.repository import Gdk, GLib, Gtk

from ledgepill.ui.panel_shared import _section_title


class CameraMirror(Gtk.Popover):
    """Pre-call camera mirror popover opened strictly on demand."""

    def __init__(self):
        super().__init__()
        self._proc: subprocess.Popen | None = None
        self._active = False
        self._gen = 0
        self._flip = True

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        box.set_margin_start(6)
        box.set_margin_end(6)

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lbl = _section_title("Camera Mirror")
        lbl.set_hexpand(True)
        flip_btn = Gtk.ToggleButton(label="Flip")
        flip_btn.set_active(True)
        flip_btn.add_css_class("panel-row-btn")
        flip_btn.connect("toggled", self._on_flip)
        head.append(lbl)
        head.append(flip_btn)

        self.picture = Gtk.Picture()
        self.picture.set_size_request(256, 192)
        self.picture.set_content_fit(Gtk.ContentFit.COVER)
        self.picture.add_css_class("mirror-preview")

        self.status_lbl = Gtk.Label(label="Ready", xalign=0.5)
        self.status_lbl.add_css_class("tile-sub")

        box.append(head)
        box.append(self.picture)
        box.append(self.status_lbl)
        self.set_child(box)

        self.connect("map", lambda *_: self.start_preview())
        self.connect("unmap", lambda *_: self.stop_preview())
        self.connect("destroy", lambda *_: self.stop_preview())

    def _on_flip(self, btn: Gtk.ToggleButton):
        self._flip = bool(btn.get_active())
        if self.get_mapped():
            self.stop_preview()
            self.start_preview()

    def start_preview(self):
        self.stop_preview()
        devs = sorted(glob.glob("/dev/video*"))
        ffmpeg = shutil.which("ffmpeg")
        if not devs:
            self.status_lbl.set_label("No /dev/video* camera found")
            return
        if not ffmpeg:
            self.status_lbl.set_label("Install ffmpeg for live mirror")
            return
        self._active = True
        self._gen += 1
        gen = self._gen
        self.status_lbl.set_label(os.path.basename(devs[0]))
        vf = ["-vf", "hflip"] if self._flip else []
        cmd = [
            ffmpeg,
            "-loglevel",
            "error",
            "-f",
            "v4l2",
            "-video_size",
            "320x240",
            "-i",
            devs[0],
            *vf,
            "-f",
            "image2pipe",
            "-vcodec",
            "bmp",
            "-r",
            "15",
            "-",
        ]
        try:
            self._proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
            )
        except OSError:
            self.status_lbl.set_label("Could not open camera")
            self._active = False
            return
        threading.Thread(
            target=self._read_frames, args=(self._proc, gen), daemon=True
        ).start()

    def _read_frames(self, proc: subprocess.Popen, gen: int):
        stdout = proc.stdout
        if stdout is None:
            return
        while self._active and gen == self._gen and proc.poll() is None:
            hdr = stdout.read(6)
            if len(hdr) < 6 or hdr[:2] != b"BM":
                break
            total = int.from_bytes(hdr[2:6], "little")
            if total <= 54 or total > 4 * 1024 * 1024:
                break
            rest = stdout.read(total - 6)
            if len(rest) < total - 6:
                break
            frame = hdr + rest
            GLib.idle_add(self._apply_frame, frame, gen)
        GLib.idle_add(self._on_stream_end, gen)

    def _apply_frame(self, frame: bytes, gen: int) -> bool:
        if not self._active or gen != self._gen:
            return False
        try:
            tex = Gdk.Texture.new_from_bytes(GLib.Bytes.new(frame))
            self.picture.set_paintable(tex)
        except GLib.Error:
            pass
        return False

    def _on_stream_end(self, gen: int) -> bool:
        if self._active and gen == self._gen and self.picture.get_paintable() is None:
            self.status_lbl.set_label("Camera busy or permission denied")
        return False

    def stop_preview(self):
        self._active = False
        self._gen += 1
        proc, self._proc = self._proc, None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=0.3)
            except subprocess.TimeoutExpired:
                proc.kill()
