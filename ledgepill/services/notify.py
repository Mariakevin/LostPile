"""Passive notification mirror + custom/webhook notification store.

Opens a private monitor connection to the session bus and watches
org.freedesktop.Notifications Notify calls without ever answering them —
KDE's (or any other) notification daemon keeps working untouched; the island
just peeks what flies by. Supports DND, blocklists, regex/keyword rules,
categories, call recognition, and persisted history.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import ClassVar

from gi.repository import Gio, GLib, GObject

_MAX_ACTIONS = 4
# "default" fires when the body is clicked, "inline-reply" needs free text;
# neither can be triggered with a plain InvokeAction call.
_UNINVOKABLE_ACTIONS = ("default", "inline-reply")


def parse_action_pairs(flat) -> list[dict]:
    """Turn the flat ``[key, label, key, label]`` Notify array into buttons."""
    items: list[dict] = []
    if not isinstance(flat, (list, tuple)):
        return items
    vals = [str(v) for v in flat]
    for i in range(0, len(vals) - 1, 2):
        key = vals[i].strip()
        label = vals[i + 1].strip()
        if not key or key in _UNINVOKABLE_ACTIONS:
            continue
        items.append({"key": key[:64], "label": (label or key)[:48]})
        if len(items) >= _MAX_ACTIONS:
            break
    return items


class NotifyService(GObject.Object):
    __gsignals__: ClassVar[dict] = {
        # app_name, summary, body, app_icon (for peeks)
        "notified": (GObject.SignalFlags.RUN_FIRST, None, (str, str, str, str)),
        # emitted whenever history changes (including while DND is enabled)
        "history-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        # incoming call detected: app_name, summary, body, icon
        "call": (GObject.SignalFlags.RUN_FIRST, None, (str, str, str, str)),
    }

    def __init__(
        self,
        blocked_apps: list[str] | None = None,
        do_not_disturb: bool = False,
        history_path: str | None = None,
        rules: list[str] | None = None,
    ):
        super().__init__()
        data_home = os.environ.get(
            "XDG_DATA_HOME", os.path.join(os.path.expanduser("~"), ".local", "share")
        )
        self.history_path = history_path or os.path.join(
            data_home, "ledge-pill", "notifications.json"
        )
        self.history = self._load_history()
        self.blocked_apps = {
            str(name).strip().casefold()
            for name in (blocked_apps or [])
            if str(name).strip()
        }
        self._rules = self._compile_rules(rules or [])
        self.do_not_disturb = bool(do_not_disturb)
        self._stopped = False
        self._pending_replies: dict[tuple[str, int], dict] = {}
        self._conn: Gio.DBusConnection | None = None
        try:
            addr = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
            self._conn = Gio.DBusConnection.new_for_address_sync(
                addr,
                Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
                | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
                None,
                None,
            )
            self._conn.call_sync(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus.Monitoring",
                "BecomeMonitor",
                GLib.Variant(
                    "(asu)",
                    (
                        [
                            (
                                "type='method_call',"
                                "interface='org.freedesktop.Notifications',"
                                "member='Notify'"
                            ),
                            (
                                "type='method_return',"
                                "sender='org.freedesktop.Notifications'"
                            ),
                        ],
                        0,
                    ),
                ),
                None,
                Gio.DBusCallFlags.NONE,
                -1,
                None,
            )
        except GLib.Error:
            self._conn = None
            return
        self._conn.add_filter(self._on_message)

    @staticmethod
    def _compile_rules(rules: list[str]) -> list[re.Pattern]:
        compiled = []
        for raw in rules:
            if not isinstance(raw, str):
                continue
            pat = raw.strip()
            if not pat:
                continue
            try:
                if len(pat) >= 2 and pat.startswith("/") and pat.endswith("/"):
                    compiled.append(re.compile(pat[1:-1], re.IGNORECASE))
                elif pat.startswith("regex:") and len(pat) > 6:
                    compiled.append(re.compile(pat[6:], re.IGNORECASE))
                else:
                    compiled.append(re.compile(re.escape(pat), re.IGNORECASE))
            except re.error:
                continue
        return compiled

    def set_dnd(self, enabled: bool) -> None:
        self.do_not_disturb = bool(enabled)

    def stop(self):
        self._stopped = True
        self._pending_replies.clear()
        if self._conn is not None and not self._conn.is_closed():
            self._conn.close(None, None)
        self._conn = None

    def clear(self):
        if self.history:
            self.history.clear()
            self._save_history()
            self.emit("history-changed")

    def dismiss(self, index: int) -> None:
        if 0 <= index < len(self.history):
            del self.history[index]
            self._save_history()
            self.emit("history-changed")

    def invoke_action(self, entry: dict, key: str) -> bool:
        """Ask the real notification daemon to run one of the entry's actions.

        The island only *observes* Notify calls, so the action has to be
        invoked on the daemon that owns the notification, by its id.
        """
        if not isinstance(entry, dict):
            return False
        try:
            notif_id = int(entry.get("id") or 0)
        except (TypeError, ValueError):
            return False
        allowed = {
            str(item.get("key"))
            for item in entry.get("action_items") or []
            if isinstance(item, dict)
        }
        clean_key = str(key or "")
        if notif_id <= 0 or clean_key not in allowed:
            return False
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return False
        if bus is None:
            return False
        try:
            bus.call(
                "org.freedesktop.Notifications",
                "/org/freedesktop/Notifications",
                "org.freedesktop.Notifications",
                "InvokeAction",
                GLib.Variant("(us)", (notif_id, clean_key)),
                None,
                Gio.DBusCallFlags.NONE,
                -1,
                None,
                None,
                None,
            )
        except (GLib.Error, TypeError):
            return False
        return True

    def push_custom(
        self,
        source: str,
        title: str,
        body: str,
        category: str = "custom",
        icon: str = "",
    ) -> None:
        self._emit(source, title, body, icon, category=category)

    def _matches_filter(self, app_s: str, sum_s: str, body_s: str) -> bool:
        if app_s.casefold() in self.blocked_apps:
            return True
        if not self._rules:
            return False
        haystack = f"{app_s}\n{sum_s}\n{body_s}"
        return any(r.search(haystack) for r in self._rules)

    def _on_message(self, conn, message, incoming):
        if not incoming or self._stopped:
            return message
        try:
            mtype = message.get_message_type()
            if (
                mtype == Gio.DBusMessageType.METHOD_CALL
                and message.get_interface() == "org.freedesktop.Notifications"
                and message.get_member() == "Notify"
            ):
                body = message.get_body()
                if body is not None:
                    unpacked = body.unpack()
                    if len(unpacked) >= 5:
                        app, _rid, icon, summary, text = unpacked[:5]
                        actions = unpacked[5] if len(unpacked) > 5 else []
                        hints = unpacked[6] if len(unpacked) > 6 else {}
                        category = ""
                        image_path = ""
                        desktop_entry = ""
                        if isinstance(hints, dict):
                            category = str(hints.get("category", "") or "")
                            image_path = str(hints.get("image-path", "") or "")
                            desktop_entry = str(hints.get("desktop-entry", "") or "")
                        eff_icon = icon or image_path or desktop_entry
                        act_list = (
                            [str(a) for a in actions]
                            if isinstance(actions, (list, tuple))
                            else []
                        )
                        try:
                            notif_id = int(_rid)
                        except (TypeError, ValueError):
                            notif_id = 0
                        sender = str(message.get_sender() or "")
                        serial = int(message.get_serial() or 0)
                        call_key = (sender, serial) if sender and serial > 0 else None
                        GLib.idle_add(
                            self._emit,
                            app,
                            summary,
                            text,
                            eff_icon,
                            category,
                            act_list,
                            notif_id,
                            call_key,
                        )
            elif mtype == Gio.DBusMessageType.METHOD_RETURN:
                body = message.get_body()
                reply_serial = int(message.get_reply_serial() or 0)
                dest = str(message.get_destination() or "")
                if body is not None and reply_serial > 0 and dest:
                    unpacked = body.unpack()
                    if unpacked:
                        returned_id = int(unpacked[0] or 0)
                        if returned_id > 0:
                            GLib.idle_add(
                                self._resolve_notification_id,
                                (dest, reply_serial),
                                returned_id,
                            )
        except (GLib.Error, ValueError, TypeError):
            pass
        return message

    def _resolve_notification_id(
        self, call_key: tuple[str, int], notif_id: int
    ) -> bool:
        if self._stopped:
            return False
        entry = self._pending_replies.pop(call_key, None)
        if entry is not None and entry in self.history and int(notif_id) > 0:
            if int(entry.get("id") or 0) != int(notif_id):
                entry["id"] = int(notif_id)
                self._save_history()
                if entry.get("action_items"):
                    self.emit("history-changed")
        return False

    def _emit(
        self,
        app,
        summary,
        text,
        icon,
        category: str = "",
        actions: list[str] | None = None,
        notification_id: int = 0,
        call_key: tuple[str, int] | None = None,
    ):
        if self._stopped:
            return False
        app_s = str(app or "")[:256]
        sum_s = str(summary or "")[:1000]
        body_s = str(text or "")[:5000]
        icon_s = str(icon or "")[:2048]
        cat_s = str(category or "").strip()[:80]
        if self._matches_filter(app_s, sum_s, body_s):
            return False
        is_call = "call" in cat_s.casefold() or (
            "incoming call" in f"{sum_s} {body_s}".casefold()
        )
        if not cat_s:
            cat_s = "call" if is_call else "general"
        entry = {
            "app": app_s,
            "summary": sum_s,
            "body": body_s,
            "icon": icon_s,
            "category": cat_s,
            "actions": actions or [],
            "action_items": parse_action_pairs(actions or []),
            "id": int(notification_id or 0),
            "is_call": is_call,
            "time": time.time(),
        }
        if call_key is not None and len(call_key) == 2 and call_key[0] and call_key[1]:
            if len(self._pending_replies) >= 64:
                self._pending_replies.pop(next(iter(self._pending_replies)))
            self._pending_replies[call_key] = entry
        self.history.insert(0, entry)
        del self.history[50:]
        self._save_history()
        self.emit("history-changed")
        if is_call:
            self.emit("call", app_s, sum_s, body_s, icon_s)
        elif not self.do_not_disturb:
            self.emit("notified", app_s, sum_s, body_s, icon_s)
        return False

    def _load_history(self) -> list[dict]:
        try:
            with open(self.history_path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return [row for row in data[:50] if isinstance(row, dict)]
        except (OSError, ValueError):
            pass
        return []

    def _save_history(self):
        try:
            parent = os.path.dirname(self.history_path)
            os.makedirs(parent or ".", mode=0o700, exist_ok=True)
            tmp = self.history_path + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.history[:50], f, ensure_ascii=False)
            os.replace(tmp, self.history_path)
        except OSError:
            pass
