"""System context snapshot and safe typed tool-calling control for the AI Assistant."""

from __future__ import annotations

import json
import os
import platform
import re
import threading
import time
from collections.abc import Callable

from gi.repository import GLib

from ledgepill import config
from ledgepill.config import VALID_ACCENT_MODES, VALID_STYLES, VALID_THEMES
from ledgepill.services.system_tools import (
    build_tool_schemas,
    read_disk_usage,
    read_power_profile,
    read_systemd_status,
    read_top_processes,
    read_uptime_and_load,
    set_power_profile,
)

_read_disk_usage = read_disk_usage
_read_systemd_status = read_systemd_status
_read_top_processes = read_top_processes

_TOOL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)


class SystemAgent:
    """Provides live desktop telemetry snapshots and typed control actions for LLMs."""

    def __init__(
        self,
        cfg: dict,
        *,
        media=None,
        audio=None,
        brightness=None,
        network=None,
        bluetooth=None,
        power=None,
        system=None,
        desktop=None,
        weather=None,
        clipboard=None,
        notifier=None,
        ollama=None,
        todos=None,
        calendar=None,
        on_dnd_change: Callable[[bool], None] | None = None,
        on_apply_config: Callable[[bool], None] | None = None,
        on_confirm_request: Callable[[str, Callable[[], dict]], None] | None = None,
        on_ui_action: Callable[[str, dict], dict] | None = None,
    ):
        self.cfg = cfg
        self.media = media
        self.audio = audio
        self.brightness = brightness
        self.network = network
        self.bluetooth = bluetooth
        self.power = power
        self.system = system
        self.desktop = desktop
        self.weather = weather
        self.clipboard = clipboard
        self.notifier = notifier
        self.ollama = ollama
        self.todos = todos
        self.calendar = calendar
        self.on_dnd_change = on_dnd_change
        self.on_apply_config = on_apply_config
        self.on_confirm_request = on_confirm_request
        self.on_ui_action = on_ui_action
        self._main_thread_id = threading.get_ident()

    def _run_on_main(self, fn: Callable[[], dict]) -> dict:
        if threading.get_ident() == self._main_thread_id:
            try:
                return fn()
            except (
                AttributeError,
                GLib.Error,
                IndexError,
                KeyError,
                OSError,
                OverflowError,
                RuntimeError,
                TypeError,
                ValueError,
            ) as exc:
                return {"ok": False, "error": str(exc)}

        done = threading.Event()
        cancelled = threading.Event()
        box: dict = {}

        def _invoke():
            if cancelled.is_set():
                done.set()
                return False
            try:
                box["res"] = fn()
            except (
                AttributeError,
                GLib.Error,
                IndexError,
                KeyError,
                OSError,
                OverflowError,
                RuntimeError,
                TypeError,
                ValueError,
            ) as exc:
                box["res"] = {"ok": False, "error": str(exc)}
            finally:
                done.set()
            return False

        GLib.idle_add(_invoke)
        if not done.wait(1.5):
            cancelled.set()
            return {"ok": False, "error": "Timed out waiting for UI thread"}
        return box.get("res", {"ok": False, "error": "Empty tool response"})

    @staticmethod
    def _bool_arg(args: dict, key: str, default: bool) -> bool | None:
        value = args.get(key, default)
        return value if isinstance(value, bool) else None

    @staticmethod
    def _bounded_int(args: dict, key: str, default: int, lo: int, hi: int) -> int:
        val = args.get(key, default)
        if isinstance(val, int) and not isinstance(val, bool):
            return max(lo, min(hi, int(val)))
        return default

    def _snap_hardware(self, data: dict):
        if self.system is not None and getattr(self.system, "last_data", None):
            sys_d = dict(self.system.last_data)
            sys_d.pop("temps", None)
            data["system"] = {
                **sys_d,
                "temps": dict(self.system.last_data.get("temps", {})),
            }
        if self.power is not None and getattr(self.power, "available", False):
            data["battery"] = {
                "percentage": round(float(self.power.percentage), 1),
                "charging": bool(self.power.charging),
                "health_pct": round(float(self.power.health_pct), 1)
                if getattr(self.power, "health_pct", -1) >= 0
                else None,
            }
        if self.audio is not None:
            data["audio"] = {
                "volume": self.audio.percent,
                "muted": bool(self.audio.muted),
                "mic_muted": bool(self.audio.mic_muted),
                "default_sink": self.audio.default_sink,
                "sinks": [
                    {
                        "name": s["name"],
                        "desc": s.get("description", s["name"]),
                        "default": bool(s.get("default")),
                    }
                    for s in getattr(self.audio, "sinks", [])[:8]
                ],
                "app_streams": list(getattr(self.audio, "sink_inputs", []))[:10],
            }
        if self.brightness is not None and getattr(self.brightness, "available", False):
            data["brightness"] = {"percent": self.brightness.percent}

    def _snap_connectivity_and_media(self, data: dict):
        if self.network is not None:
            data["network"] = {
                "connected": bool(self.network.connected),
                "name": self.network.name,
                "kind": self.network.kind,
                "wifi_enabled": bool(self.network.wifi_enabled),
                "wifi_signal": self.network.wifi_signal,
                "ip_address": getattr(self.network, "ip_address", ""),
                "nearby_wifi": [
                    n["ssid"] for n in getattr(self.network, "wifi_networks", [])[:8]
                ],
            }
        if self.bluetooth is not None:
            data["bluetooth"] = {
                "powered": bool(self.bluetooth.powered),
                "connected_device": self.bluetooth.device,
                "battery": self.bluetooth.battery,
                "devices": [
                    {
                        "name": d.get("name", ""),
                        "connected": bool(d.get("connected")),
                        "battery": d.get("battery", -1),
                    }
                    for d in self.bluetooth.devices()[:10]
                ],
            }
        if self.media is not None and getattr(self.media, "active", None) is not None:
            p = self.media.active
            data["media"] = {
                "player": p.label,
                "title": p.title,
                "artist": p.artist,
                "album": p.album,
                "status": p.status,
            }
        if self.weather is not None and getattr(self.weather, "temp", ""):
            data["weather"] = {
                "location": getattr(self.weather, "location", self.weather.city),
                "temp": self.weather.temp,
                "desc": self.weather.desc,
            }

    def _snap_workspace(self, data: dict):
        if self.desktop is not None:
            apps = [
                {
                    "name": a.get("name", ""),
                    "background": bool(a.get("background", False)),
                    "rss_mb": round(a.get("rss_mb", 0.0)),
                }
                for a in self.desktop.list_running_apps("", limit=12)
            ]
            pkg_act = getattr(self.desktop, "package_activity", "")
            build_act = getattr(self.desktop, "build_activity", "")
            agent_act = getattr(self.desktop, "agent_activity", "")
            data["desktop"] = {
                "keyboard_layout": self.desktop.keyboard_layout,
                "package_activity": pkg_act if isinstance(pkg_act, str) else "",
                "build_activity": build_act if isinstance(build_act, str) else "",
                "agent_activity": agent_act if isinstance(agent_act, str) else "",
                "running_apps": apps,
            }
        if self.notifier is not None:
            hist = list(getattr(self.notifier, "history", []) or [])
            data["notifications"] = {
                "count": len(hist),
                "recent": [
                    {
                        "app": str(n.get("app", "")),
                        "summary": str(n.get("summary", ""))[:80],
                    }
                    for n in hist[:5]
                ],
            }
        if self.clipboard is not None:
            c_hist = list(getattr(self.clipboard, "history", []) or [])
            c_pin = list(getattr(self.clipboard, "pinned", []) or [])
            data["clipboard"] = {
                "count": len(c_hist),
                "pinned_count": len(c_pin),
                "latest_preview": c_hist[0][:80] if c_hist else "",
            }
        if self.ollama is not None:
            data["local_llm"] = {
                "provider": self.cfg.get("ai_provider", "ollama"),
                "ollama_available": bool(self.ollama.available),
                "lmstudio_available": bool(self.ollama.lmstudio_available),
                "active_model": self.ollama.model,
                "running": list(self.ollama.running_details or [])[:4],
                "installed_count": len(self.ollama.models),
                "lmstudio_loaded": list(
                    getattr(self.ollama, "lmstudio_loaded", []) or []
                )[:4],
                "tokens_per_sec": getattr(self.ollama, "tokens_per_sec", 0.0),
            }
        if self.todos is not None:
            t_items = list(getattr(self.todos, "items", []) or [])
            data["focus_tasks"] = {
                "pending": sum(1 for t in t_items if not t.get("done")),
                "items": t_items[:12],
            }
        if self.calendar is not None and hasattr(self.calendar, "next_event"):
            nxt = self.calendar.next_event()
            data["calendar"] = {
                "upcoming_count": len(getattr(self.calendar, "events", []) or []),
                "next": (
                    {
                        "summary": nxt["summary"],
                        "minutes_until": nxt["minutes_until"],
                        "location": nxt.get("location", ""),
                    }
                    if nxt
                    else None
                ),
            }

    def snapshot(self) -> dict:
        def _gather() -> dict:
            uptime_s, load_avg = read_uptime_and_load()
            data: dict = {
                "time": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
                "host": {
                    "hostname": platform.node(),
                    "kernel": platform.release(),
                    "desktop": os.environ.get("XDG_CURRENT_DESKTOP", ""),
                    "uptime_seconds": uptime_s,
                    "load_avg": load_avg,
                },
            }
            self._snap_hardware(data)
            self._snap_connectivity_and_media(data)
            self._snap_workspace(data)
            data["island"] = {
                "theme": self.cfg.get("theme", "obsidian"),
                "island_style": self.cfg.get("island_style", "pill"),
                "accent_mode": self.cfg.get("accent_mode", "manual"),
                "do_not_disturb": bool(self.cfg.get("do_not_disturb", False)),
            }
            return data

        return self._run_on_main(_gather)

    def system_prompt(self, native_tools: bool = False) -> str:
        snap = json.dumps(self.snapshot(), ensure_ascii=False)
        intro = (
            "You are LedgePill's system assistant on Linux.\n"
            f"Live system state JSON: {snap}\n\n"
        )
        if native_tools:
            return (
                intro
                + "Use the provided functions directly when the user asks for live system information or a system action. "
                "Only call functions that match the request. The function schemas describe the available actions. "
                "Actions that affect the session or end an app always require the user's confirmation. "
                "After receiving function results, summarize what happened briefly. "
                "If no function is needed, answer conversationally from the live state."
            )
        return (
            intro
            + "When the user asks to check fresh telemetry or control the system, emit ONE tool call block:\n"
            '<tool_call>{"tool": "<name>", "args": {...}}</tool_call>\n'
            "Available tools:\n"
            "- get_system_snapshot {}\n"
            '- get_top_processes {"sort_by": "ram|cpu", "limit": 1..15}\n'
            "- get_disk_usage {}\n"
            '- get_systemd_status {"scope": "user|system", "include_logs": true|false}\n'
            "- get_power_profile {}\n"
            '- set_power_profile {"profile": "power-saver|balanced|performance"}\n'
            '- media_control {"action": "play_pause"|"next"|"previous"}\n'
            '- set_wifi {"enabled": true|false}\n'
            '- connect_wifi {"ssid": "<network name>"}\n'
            '- set_bluetooth {"enabled": true|false}\n'
            '- connect_bluetooth {"device": "<name>", "connect": true|false}\n'
            '- set_dnd {"enabled": true|false}\n'
            '- get_notifications {"limit": 1..12}\n'
            "- clear_notifications {}\n"
            '- search_clipboard {"query": "<text>", "limit": 1..10}\n'
            '- copy_to_clipboard {"text": "..."}\n'
            '- launch_app {"query": "<app name>"}\n'
            '- focus_app {"query": "<app or window title>"}\n'
            '- control_timer {"action": "start|pause|reset|set_minutes", "minutes": 1..180}\n'
            '- manage_todos {"action": "list|add|toggle|clear_done", "text": "...", "index": 0}\n'
            '- trigger_quick_action {"action": "caffeine_on|caffeine_off|screenshot|scan_wifi|scan_bluetooth"}\n'
            '- manage_local_llm {"action": "status|unload|load|switch_model", "model": "..."}\n'
            '- refresh_weather {"city": "optional city"}\n'
            '- get_upcoming_events {"limit": 1..10}\n'
            '- set_appearance {"theme": "obsidian|liquid-glass|frosted|midnight|amber", '
            '"island_style": "pill|waterdrop|dashboard|vertical", '
            '"accent_mode": "auto|system|artwork|manual"}\n'
            '- request_session_action {"action": "lock|suspend|reboot|poweroff"} (asks confirmation)\n'
            '- request_end_app {"query": "<app name>"} (asks confirmation)\n\n'
            "If no tool is needed, answer concisely from the live state. After a tool result, reply concisely."
        )

    def tool_schemas(self) -> list[dict]:
        """Return native function schemas for the integrations currently available."""
        available = {
            "get_system_snapshot": True,
            "get_top_processes": True,
            "get_disk_usage": True,
            "get_systemd_status": True,
            "get_power_profile": True,
            "set_power_profile": True,
            "media_control": self.media is not None,
            "set_wifi": self.network is not None,
            "connect_wifi": self.network is not None,
            "set_bluetooth": self.bluetooth is not None,
            "connect_bluetooth": self.bluetooth is not None,
            "set_dnd": self.on_dnd_change is not None,
            "get_notifications": self.notifier is not None,
            "clear_notifications": self.notifier is not None,
            "launch_app": self.desktop is not None,
            "focus_app": self.desktop is not None,
            "search_clipboard": self.clipboard is not None,
            "copy_to_clipboard": self.clipboard is not None,
            "control_timer": self.on_ui_action is not None,
            "manage_todos": self.todos is not None,
            "trigger_quick_action": (
                self.on_ui_action is not None
                or self.network is not None
                or self.bluetooth is not None
            ),
            "manage_local_llm": self.ollama is not None,
            "refresh_weather": self.weather is not None,
            "get_upcoming_events": self.calendar is not None,
            "set_appearance": True,
            "request_session_action": (
                self.desktop is not None and self.on_confirm_request is not None
            ),
            "request_end_app": (
                self.desktop is not None and self.on_confirm_request is not None
            ),
        }
        return build_tool_schemas(available)

    @staticmethod
    def parse_tool_call(text: str) -> tuple[str, dict] | None:
        m = _TOOL_RE.search(text or "")
        if not m:
            return None
        try:
            payload = json.loads(m.group(1))
        except ValueError:
            return None
        if not isinstance(payload, dict):
            return None
        tool = str(payload.get("tool") or payload.get("name") or "").strip()
        args = payload.get("args") if "args" in payload else payload.get("arguments")
        if not tool:
            return None
        return tool, (args if isinstance(args, dict) else {})

    @staticmethod
    def strip_tool_call(text: str) -> str:
        return _TOOL_RE.sub("", text or "").strip()

    def execute_tool(self, tool: str, args: dict | None = None) -> dict:
        params = args if isinstance(args, dict) else {}
        if tool in (
            "get_top_processes",
            "get_disk_usage",
            "get_systemd_status",
            "get_power_profile",
            "set_power_profile",
        ):
            return self._execute_worker_tool(tool, params)
        if (
            tool == "manage_local_llm"
            and str(params.get("action", "status")) != "switch_model"
        ):
            return self._execute_worker_tool(tool, params)
        return self._run_on_main(lambda: self._execute_sync(tool, params))

    def _execute_worker_tool(self, tool: str, args: dict) -> dict:
        if tool == "get_top_processes":
            sort_by = "cpu" if args.get("sort_by") == "cpu" else "ram"
            limit = self._bounded_int(args, "limit", 8, 1, 15)
            return {"ok": True, "processes": read_top_processes(sort_by, limit)}
        if tool == "get_disk_usage":
            return {"ok": True, "mounts": read_disk_usage()}
        if tool == "get_systemd_status":
            scope = "system" if args.get("scope") == "system" else "user"
            return read_systemd_status(scope, bool(args.get("include_logs", False)))
        if tool == "get_power_profile":
            prof = read_power_profile()
            return (
                {"ok": True, "profile": prof}
                if prof
                else {"ok": False, "error": "Power profile daemon unavailable"}
            )
        if tool == "set_power_profile":
            return set_power_profile(str(args.get("profile", "")).strip())
        if tool == "manage_local_llm":
            return self._tool_manage_local_llm(args)
        return {"ok": False, "error": f"Unknown tool '{tool}'"}

    def _tool_manage_local_llm(self, args: dict) -> dict:
        if self.ollama is None:
            return {"ok": False, "error": "Local LLM monitor unavailable"}
        act = str(args.get("action", "status")).strip()
        mod = str(args.get("model", "")).strip()
        if act == "status":
            return {
                "ok": True,
                "ollama_available": bool(self.ollama.available),
                "active_model": self.ollama.model,
                "running": list(getattr(self.ollama, "running_details", []) or []),
                "installed": list(self.ollama.models),
                "lmstudio_loaded": list(
                    getattr(self.ollama, "lmstudio_loaded", []) or []
                ),
                "tokens_per_sec": getattr(self.ollama, "tokens_per_sec", 0.0),
            }
        if act == "unload":
            ok = self.ollama.unload_model(mod)
            return {"ok": ok, "action": "unload", "model": mod or self.ollama.model}
        if act == "load":
            ok = self.ollama.preload_model(mod)
            return {"ok": ok, "action": "load", "model": mod or self.ollama.model}
        return {"ok": False, "error": f"Unsupported local LLM action '{act}'"}

    def _tool_media_control(self, args: dict) -> dict:
        act = str(args.get("action", "")).strip()
        if self.media is None or getattr(self.media, "active", None) is None:
            return {"ok": False, "error": "No active media player"}
        actions = {
            "play_pause": self.media.play_pause,
            "next": self.media.next,
            "previous": self.media.previous,
        }
        fn = actions.get(act)
        if fn is None:
            return {"ok": False, "error": f"Unknown media action '{act}'"}
        fn()
        return {"ok": True, "action": act}

    def _tool_network_bt(self, tool: str, args: dict) -> dict:
        if tool in ("set_wifi", "connect_wifi"):
            if self.network is None:
                return {"ok": False, "error": "Network service unavailable"}
            if tool == "set_wifi":
                enabled = self._bool_arg(args, "enabled", True)
                if enabled is None:
                    return {"ok": False, "error": "enabled must be a boolean"}
                self.network.set_wifi_enabled(enabled)
                return {"ok": True, "wifi_enabled": enabled}
            ssid = str(args.get("ssid", "")).strip()
            if not ssid:
                return {"ok": False, "error": "Missing SSID"}
            self.network.connect_wifi(ssid)
            return {"ok": True, "connecting_ssid": ssid}

        if self.bluetooth is None:
            return {"ok": False, "error": "Bluetooth service unavailable"}
        if tool == "set_bluetooth":
            enabled = self._bool_arg(args, "enabled", True)
            if enabled is None:
                return {"ok": False, "error": "enabled must be a boolean"}
            self.bluetooth.set_power(enabled)
            return {"ok": True, "bluetooth_powered": enabled}
        q = str(args.get("device", "")).strip().casefold()
        connect = self._bool_arg(args, "connect", True)
        if connect is None:
            return {"ok": False, "error": "connect must be a boolean"}
        for dev in self.bluetooth.devices():
            name = str(dev.get("name", ""))
            path = str(dev.get("path", ""))
            if q and (q in name.casefold() or q == path.casefold()):
                self.bluetooth.connect_device(path, connect)
                return {"ok": True, "device": name, "connect": connect}
        return {"ok": False, "error": f"No Bluetooth device matching '{q}'"}

    def _tool_manage_todos(self, args: dict) -> dict:
        if self.todos is None:
            return {"ok": False, "error": "Focus task list unavailable"}
        act = str(args.get("action", "list")).strip()
        if act == "list":
            return {"ok": True, "items": list(self.todos.items)}
        if act == "add":
            txt = str(args.get("text", "")).strip()
            if not txt:
                return {"ok": False, "error": "Task text is required"}
            ok = self.todos.add(txt)
            return {"ok": ok, "items": list(self.todos.items)}
        if act == "toggle":
            idx = args.get("index")
            if not isinstance(idx, int) or isinstance(idx, bool):
                return {"ok": False, "error": "index must be an integer"}
            if not (0 <= idx < len(self.todos.items)):
                return {"ok": False, "error": f"Task index {idx} out of range"}
            done = self.todos.toggle(idx)
            return {"ok": True, "index": idx, "done": done}
        if act == "clear_done":
            return {"ok": True, "removed": self.todos.clear_done()}
        return {"ok": False, "error": f"Unknown todo action '{act}'"}

    def _tool_set_appearance(self, args: dict) -> dict:
        changed = {}
        theme = str(args.get("theme", "")).strip()
        if theme in VALID_THEMES:
            self.cfg["theme"] = theme
            changed["theme"] = theme
        style = str(args.get("island_style", "")).strip()
        if style in VALID_STYLES:
            self.cfg["island_style"] = style
            changed["island_style"] = style
        mode = str(args.get("accent_mode", "")).strip()
        if mode in VALID_ACCENT_MODES:
            self.cfg["accent_mode"] = mode
            self.cfg["dynamic_artwork_colors"] = mode in ("auto", "artwork")
            changed["accent_mode"] = mode
        if not changed:
            return {"ok": False, "error": "No valid appearance fields supplied"}
        config.save(self.cfg)
        if self.on_apply_config is not None:
            self.on_apply_config(False)
        return {"ok": True, **changed}

    def _request_confirmed_action(self, label: str, callback) -> dict:
        if self.on_confirm_request is None:
            return {"ok": False, "error": "Confirmation handler unavailable"}
        accepted = self.on_confirm_request(label, callback)
        if accepted is False:
            return {
                "ok": False,
                "error": "Another action is already awaiting confirmation",
            }
        return {
            "ok": True,
            "pending_confirmation": label,
            "note": "Confirmation prompt shown in LedgePill AI chat.",
        }

    def _execute_sync(self, tool: str, args: dict) -> dict:
        if tool == "get_system_snapshot":
            return {"ok": True, "snapshot": self.snapshot()}
        if tool == "media_control":
            return self._tool_media_control(args)
        if tool in ("set_wifi", "connect_wifi", "set_bluetooth", "connect_bluetooth"):
            return self._tool_network_bt(tool, args)
        if tool == "set_dnd":
            enabled = self._bool_arg(args, "enabled", False)
            if enabled is None:
                return {"ok": False, "error": "enabled must be a boolean"}
            if self.on_dnd_change is not None:
                self.on_dnd_change(enabled)
            return {"ok": True, "do_not_disturb": enabled}
        if tool == "launch_app":
            if self.desktop is None:
                return {"ok": False, "error": "Desktop service unavailable"}
            q = str(args.get("query", "")).strip()
            hits = self.desktop.list_apps(q, limit=5)
            if not hits:
                return {"ok": False, "error": f"No app matching '{q}'"}
            return {"ok": self.desktop.launch_app(hits[0]["id"]), "launched": hits[0]["name"]}
        if tool == "focus_app":
            if self.desktop is None:
                return {"ok": False, "error": "Desktop service unavailable"}
            q = str(args.get("query", "")).strip().casefold()
            for app in self.desktop.list_running_apps(q, limit=10):
                if app.get("window_id"):
                    self.desktop.focus_window(app["window_id"])
                    return {"ok": True, "focused": app["name"]}
                if app.get("tray_item"):
                    self.desktop.activate_tray_item(app["tray_item"])
                    return {"ok": True, "activated": app["name"]}
            return {"ok": False, "error": f"No focusable window matching '{q}'"}
        if tool == "copy_to_clipboard":
            if self.clipboard is None or not hasattr(self.clipboard, "copy_text"):
                return {"ok": False, "error": "Clipboard service unavailable"}
            txt = str(args.get("text", ""))
            return {"ok": self.clipboard.copy_text(txt), "chars": len(txt)}
        if tool == "search_clipboard":
            if self.clipboard is None:
                return {"ok": False, "error": "Clipboard service unavailable"}
            q = str(args.get("query", "")).strip().casefold()
            limit = self._bounded_int(args, "limit", 6, 1, 10)
            pinned = set(getattr(self.clipboard, "pinned", []) or [])
            hits = [
                {"text": item[:200], "pinned": item in pinned}
                for item in getattr(self.clipboard, "history", []) or []
                if not q or q in item.casefold()
            ][:limit]
            return {"ok": True, "items": hits}
        if tool == "get_notifications":
            if self.notifier is None:
                return {"ok": False, "error": "Notification service unavailable"}
            limit = self._bounded_int(args, "limit", 8, 1, 12)
            hist = list(getattr(self.notifier, "history", []) or [])[:limit]
            return {
                "ok": True,
                "notifications": [
                    {
                        "app": str(n.get("app", "")),
                        "summary": str(n.get("summary", ""))[:120],
                        "body": str(n.get("body", ""))[:180],
                    }
                    for n in hist
                ],
            }
        if tool == "clear_notifications":
            if self.notifier is None:
                return {"ok": False, "error": "Notification service unavailable"}
            self.notifier.clear()
            return {"ok": True, "cleared": True}
        if tool == "control_timer":
            if self.on_ui_action is None:
                return {"ok": False, "error": "Timer controller unavailable"}
            act = str(args.get("action", "")).strip()
            if act not in ("start", "pause", "reset", "set_minutes"):
                return {"ok": False, "error": f"Unknown timer action '{act}'"}
            return self.on_ui_action("timer", dict(args))
        if tool == "manage_todos":
            return self._tool_manage_todos(args)
        if tool == "trigger_quick_action":
            act = str(args.get("action", "")).strip()
            if act == "scan_wifi" and self.network is not None:
                self.network.scan_wifi(rescan=True)
                return {"ok": True, "action": act}
            if act == "scan_bluetooth" and self.bluetooth is not None:
                if not self.bluetooth.powered:
                    self.bluetooth.set_power(True)
                self.bluetooth.start_discovery()
                return {"ok": True, "action": act}
            if self.on_ui_action is not None:
                return self.on_ui_action("quick_action", {"action": act})
            return {"ok": False, "error": f"Action '{act}' unavailable"}
        if tool == "manage_local_llm":
            act = str(args.get("action", "")).strip()
            mod = str(args.get("model", "")).strip()
            if act == "switch_model":
                if not mod:
                    return {"ok": False, "error": "Model name is required"}
                self.cfg["ai_model"] = mod
                config.save(self.cfg)
                if self.on_apply_config is not None:
                    self.on_apply_config(False)
                return {"ok": True, "active_model": mod}
            return self._execute_worker_tool(tool, args)
        if tool == "refresh_weather":
            if self.weather is None:
                return {"ok": False, "error": "Weather service unavailable"}
            city = str(args.get("city", "")).strip()
            if city:
                self.cfg["weather_city"] = city
                config.save(self.cfg)
                self.weather.set_city(city)
            else:
                self.weather.request(force=True)
            return {"ok": True, "city": city or self.weather.city or "auto"}
        if tool == "get_upcoming_events":
            if self.calendar is None:
                return {"ok": False, "error": "Calendar service unavailable"}
            limit = self._bounded_int(args, "limit", 5, 1, 10)
            events = list(getattr(self.calendar, "events", []) or [])[:limit]
            return {"ok": True, "events": events}
        if tool == "set_appearance":
            return self._tool_set_appearance(args)
        if tool == "request_session_action":
            act = str(args.get("action", "")).strip()
            labels = {
                "lock": "Lock screen",
                "suspend": "Suspend system",
                "reboot": "Reboot system",
                "poweroff": "Shut down system",
            }
            if act not in labels:
                return {"ok": False, "error": f"Unsupported action '{act}'"}
            if self.desktop is None:
                return {"ok": False, "error": "Desktop service unavailable"}
            return self._request_confirmed_action(
                labels[act], lambda a=act: self.desktop.power_action(a)
            )
        if tool == "request_end_app":
            if self.desktop is None:
                return {"ok": False, "error": "Desktop service unavailable"}
            q = str(args.get("query", "")).strip()
            hits = self.desktop.list_running_apps(q, limit=5)
            if not hits:
                return {"ok": False, "error": f"No running app matching '{q}'"}
            app = hits[0]
            pids = list(app["pids"])
            return self._request_confirmed_action(
                f"End {app['name']} ({len(pids)} process(es))",
                lambda p=pids: self.desktop.terminate_app(p),
            )
        return {"ok": False, "error": f"Unknown tool '{tool}'"}
