"""Linux host probes, power-profile helpers, and LLM tool schemas for SystemAgent."""

from __future__ import annotations

import os
import shutil
import subprocess

from gi.repository import Gio, GLib

from ledgepill.config import VALID_ACCENT_MODES, VALID_STYLES, VALID_THEMES

_REAL_FS = {"ext4", "ext3", "btrfs", "xfs", "f2fs", "zfs", "vfat", "exfat", "ntfs3"}
_POWER_DBUS_TARGETS = (
    ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles"),
    (
        "org.freedesktop.UPower.PowerProfiles",
        "/org/freedesktop/UPower/PowerProfiles",
    ),
)
try:
    _PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")
except (OSError, ValueError):
    _PAGE_SIZE = 4096


def read_uptime_and_load() -> tuple[float, list[float]]:
    uptime_s = 0.0
    try:
        with open("/proc/uptime") as f:
            uptime_s = round(float(f.read().split()[0]), 1)
    except (OSError, ValueError, IndexError):
        pass
    try:
        load = [round(v, 2) for v in os.getloadavg()]
    except OSError:
        load = []
    return uptime_s, load


def read_top_processes(sort_by: str = "ram", limit: int = 8) -> list[dict]:
    uid = os.getuid()
    cap = max(1, min(15, int(limit or 8)))
    rows: list[dict] = []
    try:
        pids = os.listdir("/proc")
    except OSError:
        return []
    for pid in pids:
        if not pid.isdigit():
            continue
        try:
            if os.stat(f"/proc/{pid}").st_uid != uid:
                continue
            with open(f"/proc/{pid}/comm") as f:
                comm = f.read().strip()
            if not comm:
                continue
            with open(f"/proc/{pid}/statm") as f:
                rss_pages = int(f.read().split()[1])
            with open(f"/proc/{pid}/stat") as f:
                stat_tail = f.read().rsplit(")", 1)[-1].split()
            # utime + stime (fields 14 & 15 -> index 11 & 12 after ')')
            cpu_ticks = (
                int(stat_tail[11]) + int(stat_tail[12]) if len(stat_tail) > 12 else 0
            )
            rss_mb = round((rss_pages * _PAGE_SIZE) / (1024 * 1024), 1)
            rows.append(
                {
                    "pid": int(pid),
                    "name": comm,
                    "rss_mb": rss_mb,
                    "cpu_time_ticks": cpu_ticks,
                }
            )
        except (OSError, ValueError, IndexError):
            continue
    key = (
        (lambda r: (-r["cpu_time_ticks"], -r["rss_mb"]))
        if sort_by == "cpu"
        else (lambda r: (-r["rss_mb"], -r["cpu_time_ticks"]))
    )
    rows.sort(key=key)
    return rows[:cap]


def read_disk_usage() -> list[dict]:
    mounts: list[dict] = []
    seen_devs: set[str] = set()
    try:
        with open("/proc/mounts") as f:
            lines = f.read().splitlines()
    except OSError:
        lines = []
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            continue
        dev, mnt, fstype = parts[0], parts[1], parts[2]
        if fstype not in _REAL_FS or dev in seen_devs:
            continue
        if mnt.startswith(("/snap", "/var/lib/docker", "/boot/efi")):
            continue
        try:
            st = os.statvfs(mnt)
        except OSError:
            continue
        total = st.f_blocks * st.f_frsize
        if total <= 0:
            continue
        free = st.f_bavail * st.f_frsize
        used = total - free
        seen_devs.add(dev)
        gib = 1024**3
        mounts.append(
            {
                "mount": mnt,
                "fs": fstype,
                "total_gib": round(total / gib, 1),
                "used_gib": round(used / gib, 1),
                "free_gib": round(free / gib, 1),
                "used_pct": round(100.0 * used / total, 1),
            }
        )
        if len(mounts) >= 8:
            break
    return mounts


def read_systemd_status(scope: str = "user", include_logs: bool = False) -> dict:
    sc = "system" if scope == "system" else "user"
    failed: list[str] = []
    errors: list[str] = []
    if shutil.which("systemctl"):
        cmd = ["systemctl"]
        if sc == "user":
            cmd.append("--user")
        cmd.extend(["--failed", "--no-pager", "--plain", "--no-legend"])
        try:
            out = subprocess.run(
                cmd, capture_output=True, text=True, check=False, timeout=2.0
            )
            if out.returncode == 0 and out.stdout.strip():
                failed = [
                    ln.strip() for ln in out.stdout.splitlines()[:12] if ln.strip()
                ]
        except (OSError, subprocess.SubprocessError):
            pass
    if include_logs and shutil.which("journalctl"):
        jcmd = ["journalctl"]
        if sc == "user":
            jcmd.append("--user")
        jcmd.extend(["-p", "err", "-n", "8", "--no-pager", "-o", "short-iso"])
        try:
            jout = subprocess.run(
                jcmd, capture_output=True, text=True, check=False, timeout=2.0
            )
            if jout.returncode == 0 and jout.stdout.strip():
                errors = [
                    ln.strip()[:220]
                    for ln in jout.stdout.splitlines()[:8]
                    if ln.strip()
                ]
        except (OSError, subprocess.SubprocessError):
            pass
    return {"ok": True, "scope": sc, "failed_units": failed, "recent_errors": errors}


def read_power_profile() -> str:
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        for service, path in _POWER_DBUS_TARGETS:
            try:
                res = bus.call_sync(
                    service,
                    path,
                    "org.freedesktop.DBus.Properties",
                    "Get",
                    GLib.Variant("(ss)", (service, "ActiveProfile")),
                    GLib.VariantType("(v)"),
                    Gio.DBusCallFlags.NONE,
                    600,
                    None,
                )
                val = str(res.unpack()[0] or "").strip()
                if val:
                    return val
            except GLib.Error:
                continue
    except GLib.Error:
        pass
    if shutil.which("powerprofilesctl"):
        try:
            out = subprocess.run(
                ["powerprofilesctl", "get"],
                capture_output=True,
                text=True,
                check=False,
                timeout=1.0,
            )
            if out.returncode == 0:
                return out.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


def set_power_profile(profile: str) -> dict:
    if profile not in ("power-saver", "balanced", "performance"):
        return {"ok": False, "error": f"Unsupported profile '{profile}'"}
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        for service, path in _POWER_DBUS_TARGETS:
            try:
                bus.call_sync(
                    service,
                    path,
                    "org.freedesktop.DBus.Properties",
                    "Set",
                    GLib.Variant(
                        "(ssv)",
                        (service, "ActiveProfile", GLib.Variant("s", profile)),
                    ),
                    None,
                    Gio.DBusCallFlags.NONE,
                    1200,
                    None,
                )
                return {"ok": True, "profile": profile}
            except GLib.Error:
                continue
    except GLib.Error:
        pass
    if shutil.which("powerprofilesctl"):
        try:
            out = subprocess.run(
                ["powerprofilesctl", "set", profile],
                capture_output=True,
                text=True,
                check=False,
                timeout=2.0,
            )
            if out.returncode == 0:
                return {"ok": True, "profile": profile}
            return {
                "ok": False,
                "error": (
                    out.stderr or out.stdout or "Failed to set power profile"
                ).strip(),
            }
        except (OSError, subprocess.SubprocessError) as exc:
            return {"ok": False, "error": str(exc)}
    return {"ok": False, "error": "Power profile daemon unavailable"}


def build_tool_schemas(available: dict[str, bool]) -> list[dict]:
    """Return native function schemas filtered by currently enabled services."""

    def schema(name: str, description: str, properties: dict, required=()):
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": list(required),
                    "additionalProperties": False,
                },
            },
        }

    def string(description: str) -> dict:
        return {"type": "string", "description": description}

    def boolean(description: str) -> dict:
        return {"type": "boolean", "description": description}

    def number(description: str, minimum=0, maximum=100) -> dict:
        return {
            "type": "integer",
            "description": description,
            "minimum": minimum,
            "maximum": maximum,
        }

    def enum(values, description: str) -> dict:
        return {"type": "string", "enum": list(values), "description": description}

    definitions = [
        schema("get_system_snapshot", "Read current desktop and device state.", {}),
        schema(
            "get_top_processes",
            "Inspect top user processes sorted by RAM or cumulative CPU time.",
            {
                "sort_by": enum(("ram", "cpu"), "Sort metric"),
                "limit": number("Number of processes to return", 1, 15),
            },
        ),
        schema(
            "get_disk_usage",
            "Inspect mounted real filesystem partitions and free disk space.",
            {},
        ),
        schema(
            "get_systemd_status",
            "Check failed systemd units and optional recent journal errors.",
            {
                "scope": enum(("user", "system"), "Systemd manager scope"),
                "include_logs": boolean("Include recent error journal entries"),
            },
        ),
        schema(
            "get_power_profile",
            "Read the active Linux power profile.",
            {},
        ),
        schema(
            "set_power_profile",
            "Switch Linux power profile (power-saver, balanced, or performance).",
            {
                "profile": enum(
                    ("power-saver", "balanced", "performance"),
                    "Target power profile",
                )
            },
            ("profile",),
        ),
        schema(
            "media_control",
            "Control the active media player.",
            {"action": enum(("play_pause", "next", "previous"), "Media action")},
            ("action",),
        ),
        schema(
            "set_wifi",
            "Enable or disable Wi-Fi.",
            {"enabled": boolean("True to enable Wi-Fi")},
            ("enabled",),
        ),
        schema(
            "connect_wifi",
            "Connect to a known Wi-Fi network.",
            {"ssid": string("Network name")},
            ("ssid",),
        ),
        schema(
            "set_bluetooth",
            "Enable or disable Bluetooth.",
            {"enabled": boolean("True to enable Bluetooth")},
            ("enabled",),
        ),
        schema(
            "connect_bluetooth",
            "Connect or disconnect a paired Bluetooth device.",
            {
                "device": string("Device name"),
                "connect": boolean("True to connect, false to disconnect"),
            },
            ("device", "connect"),
        ),
        schema(
            "set_dnd",
            "Enable or disable Do Not Disturb.",
            {"enabled": boolean("True to enable Do Not Disturb")},
            ("enabled",),
        ),
        schema(
            "launch_app",
            "Find and launch an installed desktop application.",
            {"query": string("Application name")},
            ("query",),
        ),
        schema(
            "focus_app",
            "Focus a running application window or activate its tray item.",
            {"query": string("Application name or window title")},
            ("query",),
        ),
        schema(
            "copy_to_clipboard",
            "Copy text to the system clipboard.",
            {"text": string("Text to copy")},
            ("text",),
        ),
        schema(
            "search_clipboard",
            "Search saved clipboard history snippets.",
            {
                "query": string("Optional search filter; omit for latest items"),
                "limit": number("Maximum items to return", 1, 10),
            },
        ),
        schema(
            "get_notifications",
            "List recent desktop notifications captured by LedgePill.",
            {"limit": number("Maximum notifications to return", 1, 12)},
        ),
        schema(
            "clear_notifications",
            "Dismiss all captured desktop notifications.",
            {},
        ),
        schema(
            "control_timer",
            "Control the focus timer (start, pause, reset, or set custom minutes).",
            {
                "action": enum(
                    ("start", "pause", "reset", "set_minutes"), "Timer action"
                ),
                "minutes": number("Duration in minutes for set_minutes", 1, 180),
            },
            ("action",),
        ),
        schema(
            "manage_todos",
            "List, add, toggle, or clean up tasks in the Focus checklist.",
            {
                "action": enum(
                    ("list", "add", "toggle", "clear_done"), "Task list action"
                ),
                "text": string("Task text for add"),
                "index": number("0-based task index for toggle", 0, 50),
            },
            ("action",),
        ),
        schema(
            "trigger_quick_action",
            "Trigger desktop quick actions: caffeine, screenshot, or Wi-Fi/BT scan.",
            {
                "action": enum(
                    (
                        "caffeine_on",
                        "caffeine_off",
                        "screenshot",
                        "scan_wifi",
                        "scan_bluetooth",
                    ),
                    "Quick action name",
                )
            },
            ("action",),
        ),
        schema(
            "manage_local_llm",
            "Inspect VRAM usage, load/unload Ollama models, or switch active model.",
            {
                "action": enum(
                    ("status", "unload", "load", "switch_model"),
                    "Local LLM management action",
                ),
                "model": string("Target model name"),
            },
            ("action",),
        ),
        schema(
            "refresh_weather",
            "Refresh weather, optionally for a city.",
            {"city": string("City name; omit to use the configured location")},
        ),
        schema(
            "get_upcoming_events",
            "List upcoming calendar meetings and events.",
            {"limit": number("Maximum events to return", 1, 10)},
        ),
        schema(
            "set_appearance",
            "Change one or more LedgePill appearance settings.",
            {
                "theme": enum(VALID_THEMES, "Theme name"),
                "island_style": enum(VALID_STYLES, "Island layout style"),
                "accent_mode": enum(VALID_ACCENT_MODES, "Accent color mode"),
            },
        ),
        schema(
            "request_session_action",
            "Request a lock, suspend, reboot, or shutdown; the user must confirm.",
            {
                "action": enum(
                    ("lock", "suspend", "reboot", "poweroff"),
                    "Requested session action",
                )
            },
            ("action",),
        ),
        schema(
            "request_end_app",
            "Request to end a running app; the user must confirm.",
            {"query": string("Running application name")},
            ("query",),
        ),
    ]
    return [
        item for item in definitions if available.get(item["function"]["name"], False)
    ]
