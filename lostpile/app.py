"""Single-instance GTK4 application entry for LostPile."""

from __future__ import annotations

import sys

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")

from gi.repository import Gdk, GLib, Gio, Gtk

from lostpile import APP_ID, CLI_NAME, __version__
from lostpile.core import config
from lostpile.ui.style import build_css
from lostpile.ui.window import IslandWindow

CLI_OPTIONS: tuple[tuple[str, str, str], ...] = (
    ("toggle", "t", "Expand or collapse the island"),
    ("smoke-test", "\0", "Start the UI briefly and exit"),
    ("print-config", "p", "Print the normalized config as JSON and exit"),
    ("quit", "q", "Quit a running instance"),
    ("version", "v", "Print version"),
)


class LostPileApp(Gtk.Application):
    """Main single-instance application driving LostPile."""

    def __init__(self):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.cfg: dict = {}
        self.window: IslandWindow | None = None
        self._css_provider: Gtk.CssProvider | None = None

        for opt, short, desc in CLI_OPTIONS:
            self.add_main_option(
                opt,
                ord(short) if short != "\0" else 0,
                GLib.OptionFlags.NONE,
                GLib.OptionArg.NONE,
                desc,
                None,
            )

    def do_command_line(self, cmdline) -> int:
        opts = cmdline.get_options_dict()
        if opts.contains("version"):
            cmdline.print_literal(f"{CLI_NAME} {__version__}\n")
            return 0
        if opts.contains("quit"):
            self.quit()
            return 0
        if opts.contains("print-config"):
            cmdline.print_literal(config.to_json(config.load()))
            return 0

        self.do_activate()

        if opts.contains("smoke-test"):
            GLib.timeout_add(300, self._quit_smoke)
            return 0
        if opts.contains("toggle") and self.window is not None:
            self.window.toggle()
        return 0

    def do_activate(self) -> None:
        self.cfg = config.load()
        self._apply_css(self.cfg)
        if self.window is None:
            self.window = IslandWindow(self, self.cfg)
            self.window.present()
        else:
            self.window.apply_config(self.cfg)
            self.window.present()

    def _quit_smoke(self) -> bool:
        self.quit()
        return False

    def _apply_css(self, cfg: dict) -> None:
        display = Gdk.Display.get_default()
        if display is None:
            return
        if self._css_provider is None:
            self._css_provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(
                display,
                self._css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )
        self._css_provider.load_from_string(build_css(cfg))


def main(argv: list[str] | None = None) -> int:
    args = sys.argv if argv is None else argv
    if any(flag in args[1:] for flag in ("-v", "--version")):
        sys.stdout.write(f"{CLI_NAME} {__version__}\n")
        return 0
    app = LostPileApp()
    return app.run(args)
