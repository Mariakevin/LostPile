"""Passive desktop notification monitor via org.freedesktop.DBus.Monitoring."""

from __future__ import annotations

import threading
from collections.abc import Callable

from gi.repository import Gio, GLib

from lostpile import APP_NAME

_NOTIFY_IFACE = "org.freedesktop.Notifications"
_MON_IFACE = "org.freedesktop.DBus.Monitoring"
_MON_PATH = "/org/freedesktop/DBus"


def parse_notify_payload(args: tuple | object) -> tuple[str, str, str] | None:
    """Extract ``(app_name, summary, body)`` from a Notifications.Notify call body."""
    if not isinstance(args, tuple) or len(args) < 5:
        return None
    app_name = str(args[0] or "").strip()
    summary = str(args[3] or "").strip()
    body = str(args[4] or "").strip()
    if app_name == APP_NAME or (not summary and not body):
        return None
    return app_name, summary or app_name or "Notification", body


class NotifyService:
    """Mirrors notifications passively on a dedicated D-Bus monitor connection."""

    def __init__(self, on_notify: Callable[[str, str, str], None]):
        self._on_notify = on_notify
        self._mon_conn: Gio.DBusConnection | None = None
        self._filter_id = 0
        self._stopped = True
        self._gen = 0

    def start(self) -> None:
        if not self._stopped:
            return
        self._stopped = False
        self._gen += 1
        gen = self._gen
        threading.Thread(
            target=self._connect_worker, args=(gen,), daemon=True, name="lostpile-notify"
        ).start()

    def _connect_worker(self, gen: int) -> None:
        conn: Gio.DBusConnection | None = None
        try:
            addr = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
            conn = Gio.DBusConnection.new_for_address_sync(
                addr,
                Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
                | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
                None,
                None,
            )
            conn.call_sync(
                "org.freedesktop.DBus",
                _MON_PATH,
                _MON_IFACE,
                "BecomeMonitor",
                GLib.Variant(
                    "(asu)",
                    (
                        [
                            f"type='method_call',interface='{_NOTIFY_IFACE}',member='Notify'"
                        ],
                        0,
                    ),
                ),
                None,
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
        except GLib.Error:
            if conn is not None:
                try:
                    conn.close_sync(None)
                except GLib.Error:
                    pass
            return

        if self._stopped or gen != self._gen:
            try:
                conn.close_sync(None)
            except GLib.Error:
                pass
            return

        GLib.idle_add(self._finish_start, conn, gen)

    def _finish_start(self, conn: Gio.DBusConnection, gen: int) -> bool:
        if self._stopped or gen != self._gen:
            try:
                conn.close_sync(None)
            except GLib.Error:
                pass
            return False
        self._mon_conn = conn
        self._filter_id = conn.add_filter(self._on_bus_message)
        return False

    def stop(self) -> None:
        self._stopped = True
        self._gen += 1
        conn = self._mon_conn
        self._mon_conn = None
        if conn is not None:
            if self._filter_id:
                conn.remove_filter(self._filter_id)
                self._filter_id = 0
            try:
                conn.close_sync(None)
            except GLib.Error:
                pass

    def _on_bus_message(
        self, _conn, message: Gio.DBusMessage, incoming: bool
    ) -> Gio.DBusMessage:
        if (
            self._stopped
            or not incoming
            or message.get_message_type() != Gio.DBusMessageType.METHOD_CALL
        ):
            return message
        if message.get_interface() != _NOTIFY_IFACE or message.get_member() != "Notify":
            return message
        body = message.get_body()
        if body is None:
            return message
        try:
            unpacked = body.unpack()
        except (GLib.Error, TypeError, ValueError):
            return message
        parsed = parse_notify_payload(unpacked)
        if parsed is None:
            return message
        app_name, summary, text = parsed
        GLib.idle_add(self._deliver, app_name, summary, text, self._gen)
        return message

    def _deliver(self, app_name: str, summary: str, text: str, gen: int) -> bool:
        if not self._stopped and gen == self._gen:
            self._on_notify(app_name, summary, text)
        return False
