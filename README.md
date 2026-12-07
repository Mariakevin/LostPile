# LostPile

**LostPile `1.0.0`** is a Linux-only **Dynamic Island** built with **Python**, **Qt 6 Quick (QML)**, **`LayerShellQt`**, real-time **KWin backdrop blur**, and a compiled **GLSL card-stock surface shader**. It anchors cleanly to the top center of Wayland compositors (`KDE Plasma`, `Hyprland`, `Sway`, `Niri`), and it reads as a sheet of archive card stock rather than a pane of glass.

**Typography** ships with the app: **Instrument Serif** for the wordmark and section headings, **IBM Plex Mono** for every number, timestamp, label, and control. Both are bundled OFL fonts, so no font install is required. The full visual specification lives in [`DESIGN.md`](DESIGN.md).

---

## Features (v1.0.0)

- **Card-Stock GPU Shell**: `glass_shell.frag` compiled with `qsb` draws a vertical stock gradient, fine achromatic paper grain, a 1px hairline, an inner top rule, and a left-edge accent bleed, with crisp paper shadows and spring-animated sizing across **Capsule**, **Notch**, **Card**, and **Slim** shapes.
- **Single Automatic Pill**: Displays album art, track title, animated `EqBars`, and a segmented battery gauge when an MPRIS player is active, or cursor-tracking spring-eased **Mascot Eyes** (which gently fall asleep when idle) with a minute-aligned clock (`24h`/`12h`), the same gauge, and a DND stamp.
- **Automatic Accent Color**: Syncs accents automatically (`accent_mode = "auto"`) from active track cover art (`GdkPixbuf`) when music plays or from your desktop theme (`org.freedesktop.portal.Settings` / `kdeglobals`) when idle, with `artwork`, `system`, and `manual` options. Accent is reserved for stamps, meters, focus, and active states.
- **Expanded Card**: A layered stack of a bottom sheet, an offset middle slip, and a front sheet with a folded dog-ear. The front sheet carries the Instrument Serif wordmark, mono data, an active media hero with a ticked seek scrubber, VU-style level bars, and a receipt-style notification strip with a square dismiss control.
- **Event-Driven System Peeks** *(zero tight polling)*:
  - **MPRIS2 Media**: Auto-elects active player over session D-Bus and caches artwork safely in `~/.cache/lost-pile/art`.
  - **Volume & Brightness OSD**: Watches PipeWire/PulseAudio (`pactl subscribe`) and `/sys/class/backlight/*` (`Gio.FileMonitor`).
  - **Battery & Power**: Watches `org.freedesktop.UPower` `DisplayDevice` for plug/unplug and low-battery (`≤ 20%`) alerts.
  - **Passive Notification Mirroring**: Listens on a dedicated `org.freedesktop.DBus.Monitoring` session connection without interfering with your existing notification daemon, respecting **Do Not Disturb**.
- **Live Qt Quick Preferences**: Toggleable preferences window (`lost-pile --settings` or card gear button) for layer (`top` / `overlay`), top panel overlap, margin, monitor selection, surface opacity, accent mode/color, peek duration, DND, and module toggles, with lever switches, ruled sliders, stamp choices, square pickers, keyboard focus rings, and the version in the footer.

Four stocks ship in Preferences: **Smoke** (default, translucent warm charcoal), **Card Stock** (near-black opaque), **Vellum** (light paper), and **Blueprint** (cool slate). Four shapes: **Capsule**, **Notch**, **Card** (default), and **Slim**. Theme and shape keys in `config.json` are unchanged, so existing configs keep working; new installs default to Card.

---

## Requirements (Linux)

- Python `>= 3.11` with **`PySide6`** matching your system Qt 6 (`python3-pyside6` recommended on Fedora) and **`PyGObject`** (`gi` for D-Bus services and `GdkPixbuf`)
- `Qt 6 Quick`, `QtQuick.Effects`, `qt6-wayland`, `layer-shell-qt` (`org.kde.layershell`), and `kf6-kwindowsystem` (for live KWin backdrop blur)
- Optional: `pactl` (PipeWire/PulseAudio volume OSD)

On Fedora:
```bash
sudo dnf install python3-pyside6 python3-gobject qt6-qtdeclarative qt6-qtwayland layer-shell-qt kf6-kwindowsystem gdk-pixbuf2
```

---

## Run & Install

Run straight from the repository:

```bash
python3 -m lostpile
```

Or install into `~/.local` with desktop entry, icon, AppStream metadata, and `systemd --user` service:

```bash
chmod +x packaging/install.sh
./packaging/install.sh
systemctl --user enable --now lost-pile.service
```

### CLI & Controls

```bash
lost-pile                    # start (single instance)
lost-pile --toggle           # expand / collapse (-t)
lost-pile --settings         # open / close Preferences (-s)
lost-pile --dnd              # toggle Do Not Disturb (-d)
lost-pile --notify "Hello"   # push a test peek (-n)
lost-pile --quit             # stop running instance (-q)
lost-pile --version          # print lost-pile 1.0.0 (-v)
```

- **Left-click** pill: expand card (or dismiss active peek)
- **Right-click** island: toggle expand / collapse
- **×** button or **`Escape`**: collapse back to pill

Config lives at `~/.config/lost-pile/config.json`, and album-art cache at `~/.cache/lost-pile/art/`.

---

## Development & Verification

```bash
python3 -m compileall -q lostpile tests
QT_QPA_PLATFORM=offscreen python3 -m unittest discover tests -v
desktop-file-validate data/io.github.lostpile.LostPile.desktop
xmllint --noout data/io.github.lostpile.LostPile.metainfo.xml
appstreamcli validate --no-net data/io.github.lostpile.LostPile.metainfo.xml
python3 -m lostpile --version
```

---

## License

[MIT](LICENSE)
