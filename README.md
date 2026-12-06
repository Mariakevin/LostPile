<h1 align="center">LedgePill</h1>

<p align="center">
  <b>The iPhone's Dynamic Island — rebuilt natively for your Linux desktop.</b><br>
  A little black island lives at the top of your screen. It breathes with your music,<br>
  peeks when something happens, and blooms into a full card when you ask.<br>
  <i>Fluid. Native. Light on your battery.</i>
</p>

<p align="center">
  Linux &nbsp;·&nbsp; GTK4 &nbsp;·&nbsp; Wayland &nbsp;&nbsp;|&nbsp;&nbsp; v1.0.0 &nbsp;·&nbsp; MIT
</p>

<p align="center">
  <b><a href="https://mariakevin.github.io/LedgePill/demo.html">▶ Play with the interactive demo in your browser</a></b>
</p>

---

## Quick start

Linux, one line:

```bash
curl -fsSL https://raw.githubusercontent.com/Mariakevin/LedgePill/main/packaging/install.sh | sudo bash
ledge-pill                                        # run it
systemctl --user enable --now ledge-pill.service  # keep it
```

Package-manager installs for Arch, Debian/Ubuntu and Fedora are in [Install](#install).

---

## Contents

| Get started | Go deeper |
|---|---|
| [What is LedgePill?](#what-is-ledgepill) | [Light on your battery](#light-on-your-battery--by-architecture) |
| [Feature tour](#feature-tour) | [Architecture](#architecture) |
| [Install](#install) | [Configuration](#configuration) |
| [CLI](#cli) | [Hacking](#hacking) |
| [FAQ](#faq) | [Design system](#design-system) |
| [License](#license) | |

---

## What is LedgePill?

LedgePill is a **native Dynamic Island for the Linux desktop** — the small, animated pill that lives at the top of your screen and reacts to everything: music, volume, battery, notifications, network, Bluetooth, weather, your Pomodoro timer, even your AI assistant.

Built with **GTK4, Libadwaita, and Wayland layer-shell** with **zero web runtimes**. No Electron. No web views. Just native Linux widgets, D-Bus signals, and Cairo drawing.

> Most of the time it's a quiet pill with the clock. Play some music and it picks up the track. Touch your volume keys and it becomes an OSD. Plug in the charger, connect your earbuds, switch Wi-Fi, or get a notification and it **peeks** to tell you — then melts back into a pill. Click it and it **blooms** into a full card.

### At a glance

| | |
|---|---|
| **What it is** | A Dynamic Island for your Linux desktop — pill, peeks and a full card |
| **Platform** | Linux (Wayland layer-shell + floating fallback) |
| **Built with** | Python 3.11+ · GTK4 · Libadwaita — no Electron, no web views |
| **Footprint** | ≈ 0.2 % idle CPU, ≈ 110 MB PSS on KDE Plasma / Wayland |
| **Install** | Arch, Debian/Ubuntu, Fedora, or one script |
| **License** | MIT |

---

## Feature tour

### 🎵 Media
- **Every MPRIS player** (Spotify, Firefox, mpv, Elisa, …): album art, title/artist/album, seek bar, prev/play/next.
- The island **elects the active player**, so a paused podcast never hides the song you started.
- With [cava](https://github.com/karlstav/cava) installed, the five EQ bars follow the **actual audio spectrum**, beat by beat — and the cava process only exists while music plays and the bars are on screen.
- **Synced lyrics** fetched once per song from lrclib.net, riding along in the pill.

### 🧩 Pill faces — a deck you flip through
The collapsed island is a **deck of faces** cycled by click or horizontal swipe:
`auto` · `status` · `lyrics` · `title` · `compact` · `clock` · `battery` · `weather` · `bluetooth` · `ollama` · `mascot`.

Pick which faces are in the cycle from Settings. Right-click opens the full card; click empty card space (or drift away) to close it.

### 🐾 Mascot eyes
A clock face with **cursor-tracking animated eyes** — normal, sleepy, working (AI busy), or attention. The eyes follow your pointer across the whole screen via a global cursor watcher.

### 💧 Fluid morphs
One surface that interpolates between pill, peek and card, with hover growth — exactly like the one on the phone.

### 🔊 Volume & brightness OSD
The pill widens into a level bar the moment you touch your volume or brightness keys. Expanded card shows current volume, mic mute state, and display brightness.

### 🔋 Battery
Charge ring in the expanded card; peeks on plug/unplug.

### 🌐 Network & Bluetooth
- Connectivity chip + peeks on Wi-Fi/Ethernet changes.
- Connected Bluetooth device chip with **battery level**, peeks on connect/disconnect.

### 🌤 Weather
Current conditions in the card, fetched only when you open it (and at most every 30 minutes).

### 🔔 Notifications
- Mirrored **passively** from the session bus — your normal notification daemon keeps working untouched.
- Suppress peeks with **Do Not Disturb**; filter named applications.
- Up to 50 notifications persisted locally with **owner-only file permissions**; *Clear* removes them.
- Buttons attached to a notification (e.g. **Reply**, **Open**) are invoked on the notification daemon; actions that only re-open a notification are hidden.

### 📡 Webhook messages
Authenticated local scripts send a short message to the island through a **loopback-only HTTP endpoint**. Bearer token stored with owner-only permissions in `$XDG_DATA_HOME/ledge-pill/webhook-token`.

### 📰 Information feeds
Optional **RSS/Atom and JSON endpoints** appear in the expanded card. Configure sources in `~/.config/ledge-pill/config.json`; they refresh every five minutes while the card is open.

### 🔇 Mute indicators
Reads system volume and microphone mute state for on-screen indicators.

### ⚡ Quick toggles
- **Caffeine** — blocks sleep via `systemd-inhibit`.
- **Screenshot** shortcut.

### 📊 System stats
CPU and RAM readout, sampled **only while the card is open**.

### 🤖 AI assistant
Local **Ollama** or **LM Studio**, with optional **Claude, Gemini, OpenRouter**. Local providers use native function calling for device controls; Ollama and LM Studio are discovered independently. System context and device controls are **disabled by default**; enabling them can share live device context with the selected remote provider. The assistant exposes only currently available LedgePill actions; shutdown, reboot, suspend, lock, and ending an app still require confirmation.

### 👨‍💻 Developer activity
Reports detected **Claude Code, Codex, Aider, OpenCode, and Goose** processes, along with builds and package installs. Detection is limited to processes owned by the current user and shows tool names **without retaining or displaying prompts or command text**.

### 🤖 Coding agents

Optional **agent sessions** (opt-in via `coding_agents`) list live processes and their current state in the expanded card.
Tool approvals are opt-in too: with `agent_approvals` enabled, agent hooks can ask **Allow / Deny / Always / Deny for this session** on the island's card instead of running silently. Command text is only shown if `agent_show_commands` is enabled, and the request blocks the hook until you answer (or `agent_approval_timeout` seconds pass).

### 🍅 Pomodoro & tasks
- A 25-minute focus timer; while it runs, the countdown rides along in the pill. Optional automatic cycles add 5-minute breaks and a 15-minute break after every fourth focus round.
- Create and complete tasks in the expanded card; the task list persists between launches.

### ⚙️ Settings
Every option lives in a **native preferences window** (the gear in the card, or `ledge-pill --settings`) and applies instantly.

---

## Design system

LedgePill ships a small but deliberate visual language:

| Token | Values |
|---|---|
| **Themes** | `obsidian` · `liquid-glass` · `frosted` · `midnight` · `amber` |
| **Styles** | `pill` · `dashboard` · `vertical` · `waterdrop` · `notch` |
| **Animations** | `fluid` · `snappy` · `gentle` |
| **Accent modes** | `manual` · `auto` · `system` · `artwork` |
| **Fullscreen behavior** | `ignore` · `hide` · `compact` |

Accent color can be fixed, derived from the playing artwork, or pulled from the system. Fullscreen windows can be ignored, hidden-behind, or compacted automatically.

---

## Light on your battery — by architecture

Most service updates are **event-driven over DBus**. Desktop activity and privacy indicators use short, bounded checks; CPU and RAM sampling starts only while the expanded card is open:

| While | What runs |
|---|---|
| **Idle** | One wake per minute, aligned to the minute, to redraw the clock |
| **Music playing** | EQ bars animate; seek bar ticks at 1 Hz only while the card is open |
| **Volume changed** | Events from a sleeping `pactl subscribe` pipe |
| **Anything else** | Battery, network, media and notifications are pure DBus signals |
| **Their modules on** | Desktop state every 3 s, privacy indicators every 4 s |
| **Clicks outside** | Nothing — the layer surface hugs the island, so the compositor never wakes the app |

Measured on the machine it was built on (Arch, KDE Plasma / Wayland):
**≈ 0.2 % CPU when idle** and **≈ 110 MB PSS** (most of it shared GTK pages).

---

## Architecture

```mermaid
flowchart LR
    subgraph UI["GTK4 UI (layer-shell)"]
        Pill[Pill]
        Peek[Peek]
        Card[Expanded card]
        Settings[Preferences]
    end
    subgraph Services["Event-driven services"]
        Mpris[MPRIS]
        Audio[Audio / Volume]
        Power[UPower]
        Net[NetworkManager]
        BT[BlueZ]
        Notify[Notifications]
        Sys[System stats]
        AI[AI assistant]
    end
    subgraph Backends["Platform backends"]
        Layer[gtk4-layer-shell]
        DBus[D-Bus]
        Pactl[pactl subscribe]
    end
    Services --> DBus
    Audio --> Pactl
    UI --> Layer
    Mpris --> UI
    Audio --> UI
    Power --> UI
    Net --> UI
    BT --> UI
    Notify --> UI
```

Single instance. Layer surface anchors to the top edge and hugs the island exactly, so input outside it never wakes the process.

---

## Install

| Platform | How |
|---|---|
| **Arch Linux** | `cd packaging && makepkg -si` |
| **Debian 12+ / Ubuntu 24.04+** | `.deb` from [Releases](https://github.com/Mariakevin/LedgePill/releases) |
| **Fedora** | `.rpm` from [Releases](https://github.com/Mariakevin/LedgePill/releases) |
| **Any distro** | `packaging/install.sh` |

### Arch Linux

```bash
git clone https://github.com/Mariakevin/LedgePill
cd LedgePill/packaging && makepkg -si
```

### Debian 12+ / Ubuntu 24.04+

Grab the `.deb` from [Releases](https://github.com/Mariakevin/LedgePill/releases), or:

```bash
sudo apt install ./ledge-pill_*.deb
```

APT installs package dependencies automatically. Python 3.11+ required.
`libgtk4-layer-shell0` is optional and not available in every Ubuntu release;
without it, the app uses a floating window instead of a compositor layer surface.

### Fedora

```bash
sudo dnf install ledge-pill-*.rpm   # from Releases
```

### Any distro

```bash
curl -fsSL https://raw.githubusercontent.com/Mariakevin/LedgePill/main/packaging/install.sh | sudo bash
```

### Start it

```bash
ledge-pill                                        # try it
systemctl --user enable --now ledge-pill.service  # keep it
```

Works natively on Wayland compositors that speak layer-shell:
**KDE Plasma, Hyprland, Sway, river, Wayfire** and friends.
On GNOME Wayland (no layer-shell for apps) it falls back to a plain floating window.

---

## Configuration

Everything is editable from the settings window; the JSON at
`~/.config/ledge-pill/config.json` is the backing store:

| Key | Default | Meaning |
|---|---|---|
| `margin_top` | `0` | px between screen edge and island |
| `overlap_panel` | `true` | sit on top of bars/panels instead of below them |
| `monitor` | `""` | connector name (`DP-1`, `HDMI-A-1`); empty = primary |
| `layer` | `"top"` | `"overlay"` to float above fullscreen apps too |
| `idle_clock` | `true` | show the clock in the idle pill |
| `pill_face` | `"auto"` | current face (cycled by click / swipe) |
| `pill_faces` | `["auto", "status", "lyrics", "title", "clock"]` | faces in the cycle: `auto`, `status`, `lyrics`, `title`, `compact`, `clock`, `battery`, `weather`, `bluetooth`, `ollama`, `mascot` |
| `click_action` | `"wake"` | left click: `wake` (mascot/AI wobble, click again to expand), `expand`, or `cycle` |
| `opacity` | `0.97` | island background opacity, 0.3 – 1.0 |
| `clock_24h` | `true` | 24-hour clock |
| `pill_battery` | `true` | battery in the pill while charging or below 30% |
| `peek_seconds` | `2.2` | how long peeks stay up |
| `modules` | all on | toggleable modules: `assistant`, `battery`, `bluetooth`, `brightness`, `clipboard`, `desktop`, `feeds`, `kdeconnect`, `lyrics`, `music`, `network`, `notifications`, `ollama`, `privacy`, `system`, `todos`, `toggles`, `volume_osd`, `weather`, `calendar`, `camera_mirror`, `coding_agents` |
| `weather_city` | `""` | wttr.in place name; empty = automatic |
| `feeds` | `[]` | RSS/Atom or JSON feed objects (`name`, `type`, `url`) |
| `do_not_disturb` | `false` | keep notifications in history without showing peeks |
| `notification_blocklist` | `[]` | notification application names to ignore |
| `webhook_port` | `17334` | loopback port for authenticated local notification scripts |
| `coding_agents` | `true` | track coding-agent sessions in the card |
| `agent_approvals` | `false` | let agent hooks ask for permission inside the island |
| `agent_show_commands` | `false` | show the exact command being approved |
| `agent_auto_expand` | `true` | expand the island when an approval prompt appears |
| `agent_approval_timeout` | `120` | seconds before an unanswered approval is denied |
| `shortcuts_enabled` | `true` | bind the built-in global shortcuts through the XDG GlobalShortcuts portal |
| `shortcuts` | see below | portal key bindings: `{"toggle": "Super+I", "dnd": "Super+Shift+D", "lock": "Super+Shift+L"}` |
| `ai_provider` | `"ollama"` | AI assistant backend: local Ollama/LM Studio or a remote API |
| `ai_model` | `""` | Optional model name override; otherwise the first available local model is used |
| `ai_system_control` | `false` | opt in to sharing live device context and enabling assistant controls |
| `ai_api_key` | `""` | API key for a selected remote AI provider |
| `accent` | `"#ff9f0a"` | accent color |

Local model servers default to Ollama on `127.0.0.1:11434` and LM Studio on
`127.0.0.1:1234`. Set `OLLAMA_HOST` or `LMSTUDIO_HOST` to use another local
address. The assistant exposes only currently available LedgePill actions;
shutdown, reboot, suspend, lock, and ending an app still require confirmation.

### Feeds

Example feed configuration:

```json
{
  "feeds": [
    {"name": "Project news", "type": "rss", "url": "https://example.org/feed.xml"},
    {"name": "Status", "type": "json", "url": "https://example.org/status.json"}
  ]
}
```

RSS/Atom sources use their entry title, summary/description and link. JSON
sources may return an array or an object containing an `items`, `entries`,
`results` or `data` array; each entry should have `title` (or `name`/`text`)
and may include `summary`/`description` and `url`/`link`.

### Webhooks

Send a local webhook notification with the private token generated on first
launch:

```bash
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
TOKEN="$(cat "$DATA_HOME/ledge-pill/webhook-token")"
curl --fail --silent -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"app":"Build","title":"Build finished","body":"All checks passed."}' \
  http://127.0.0.1:17334/notify
```

### Agent sessions

Report what a coding agent is doing through the same loopback endpoint:

```bash
curl --fail --silent -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"agent":"Codex","state":"working","message":"Editing files","session":"s1","project":"api","tool":"Read"}' \
  http://127.0.0.1:17334/agent
```

### Agent approvals

Approval is opt-in (`"agent_approvals": true` in the config). When enabled, an
agent hook POSTs the tool it wants to run and blocks until the island answers:

```bash
curl --fail --silent -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"session":"s1","agent":"Claude Code","tool":"Bash","detail":"rm -rf build","command":"rm -rf build"}' \
  http://127.0.0.1:17334/agent/approval
```

The island shows an approval prompt with **Allow**, **Always** (for the session),
**Deny**, or **Deny for this session**. A timeout (`agent_approval_timeout`
seconds, default 120) denies unanswered requests, and the command is only shown
when `agent_show_commands` is enabled.

Claude Code `PreToolUse` hooks can use the bundled bridge
(`scripts/ledge-pill-approval-hook.py`) to do this automatically:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "python3 /path/to/ledge-pill/scripts/ledge-pill-approval-hook.py"
          }
        ]
      }
    ]
  }
}
```

### Global shortcuts

The built-in **show/hide island**, **toggle Do Not Disturb**, and **lock**
shortcuts are provided through the XDG GlobalShortcuts portal (KDE, GNOME 48+).
They are bound from the "Global shortcuts" group in the settings window.

---

## CLI

```
ledge-pill             start (single instance)
ledge-pill --toggle    expand / collapse a running island
ledge-pill --settings  open the settings window
ledge-pill --quit      stop it
```

---

## Hacking

```bash
git clone https://github.com/Mariakevin/LedgePill && cd LedgePill
python -m ledgepill                  # run from the tree
python scripts/demo-player.py        # fake MPRIS player to exercise the UI
python -m unittest discover tests    # tests
```

The screenshots in `docs/` are generated, not hand-cropped — real widgets, real
CSS, rendered headless: `scripts/render-shots.py`. The demo GIF is recorded
the same way (`scripts/record-demo.py`). The docs site is three static pages in
`docs/` — `index.html`, `demo.html`, `install.html`, sharing `style.css` —
published at <https://mariakevin.github.io/LedgePill/>.

---

## FAQ

### Is there a Dynamic Island for Linux?

Yes — LedgePill is a native GTK4 + layer-shell island for KDE Plasma,
Hyprland, Sway and any wlr compositor — Apple-style pill morphs, MPRIS media
controls, volume OSD, notification peeks, all measured at ~0.2 % idle CPU.
Arch, Debian/Ubuntu and Fedora packages are in
[Releases](https://github.com/Mariakevin/LedgePill/releases).

### How is this different from the notch / punch hole "island" apps?

LedgePill is built natively for Linux (no Electron, no web views) and uses
DBus notifications for most system events, with small periodic checks for
desktop activity and privacy indicators. CPU and RAM sampling runs only while
the expanded card is open.

---

## License

[MIT](LICENSE) © Marco Zorn

---

<p align="center">
  <b>If LedgePill lives on your screen, <a href="https://github.com/Mariakevin/LedgePill">leave it a ⭐</a> — it's how other people find it.</b>
</p>

<p align="center">
  <a href="#top">Back to top</a> &nbsp;·&nbsp;
  <a href="https://github.com/Mariakevin/LedgePill/releases">Releases</a> &nbsp;·&nbsp;
  <a href="https://github.com/Mariakevin/LedgePill/issues">Issues</a> &nbsp;·&nbsp;
  <a href="https://github.com/Mariakevin/LedgePill">GitHub</a>
</p>
