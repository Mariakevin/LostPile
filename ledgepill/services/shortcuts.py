"""Global hotkeys through the XDG GlobalShortcuts portal.

Compositors own the shortcut namespace on Wayland, so the island cannot grab
keys itself.  The portal (implemented by KDE and GNOME 48+) lets us ask for a
handful of named shortcuts and get ``Activated`` when the user presses one.

Everything here is best-effort: if the portal or its backend is missing the
settings stay inert instead of breaking startup.
"""

from __future__ import annotations

import logging
import secrets
from typing import ClassVar

from gi.repository import Gio, GLib, GObject

PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
GS_IFACE = "org.freedesktop.portal.GlobalShortcuts"
REQUEST_IFACE = "org.freedesktop.portal.Request"
SESSION_IFACE = "org.freedesktop.portal.Session"

SHORTCUT_DESCRIPTIONS: dict[str, str] = {
    "toggle": "Show or hide the LedgePill island",
    "dnd": "Toggle Do Not Disturb",
    "lock": "Lock the session",
}

_MODIFIERS: dict[str, str] = {
    "super": "<Super>",
    "meta": "<Super>",
    "win": "<Super>",
    "windows": "<Super>",
    "logo": "<Super>",
    "ctrl": "<Control>",
    "control": "<Control>",
    "alt": "<Alt>",
    "option": "<Alt>",
    "shift": "<Shift>",
    "hyper": "<Hyper>",
}

_KEYS: dict[str, str] = {
    "space": "space",
    "enter": "Return",
    "return": "Return",
    "tab": "Tab",
    "esc": "Escape",
    "escape": "Escape",
    "backspace": "BackSpace",
    "delete": "Delete",
    "del": "Delete",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "pageup": "Page_Up",
    "pgup": "Page_Up",
    "pagedown": "Page_Down",
    "pgdown": "Page_Down",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "print": "Print",
    "pause": "Pause",
    "comma": "comma",
    "period": "period",
    "slash": "slash",
    "minus": "minus",
    "equal": "equal",
    "plus": "plus",
}


def _parse_key_name(key: str) -> str:
    low = key.casefold()
    if low in _KEYS:
        return _KEYS[low]
    if len(key) == 1:
        return key.lower()
    if low.startswith("f") and low[1:].isdigit():
        num = int(low[1:])
        if 1 <= num <= 24:
            return f"F{num}"
    return ""


def accel_to_trigger(accel: str) -> str:
    """Convert ``Super+Shift+D`` into the portal's ``<Super><Shift>d`` form.

    Input that already looks like a GTK accelerator (``<Super>i``) is returned
    untouched, and an unparseable string simply yields an empty trigger so the
    compositor can pick a default.
    """
    raw = str(accel or "").strip()
    if not raw:
        return ""
    if raw.startswith("<"):
        return raw
    parts = [p.strip() for p in raw.split("+") if p.strip()]
    if len(parts) < 2 or len(parts) > 4:
        return ""
    key = parts[-1]
    mods: list[str] = []
    for part in parts[:-1]:
        mod = _MODIFIERS.get(part.casefold())
        if mod is None or mod in mods:
            return ""
        mods.append(mod)
    name = _parse_key_name(key)
    if not name:
        return ""
    return "".join(mods) + name


def shortcut_bindings(shortcuts: dict) -> list[dict]:
    """Build the portal shortcut list from the config ``shortcuts`` mapping."""
    rows: list[dict] = []
    if not isinstance(shortcuts, dict):
        return rows
    for key, description in SHORTCUT_DESCRIPTIONS.items():
        accel = shortcuts.get(key, "")
        if not isinstance(accel, str) or not accel.strip():
            continue
        trigger = accel_to_trigger(accel)
        if not trigger:
            # nothing the compositor could bind; skip instead of guessing
            continue
        rows.append(
            {"id": key, "description": description, "trigger": trigger}
        )
    return rows


def _request_path_for(sender: str, token: str) -> str:
    ident = str(sender or "").lstrip(":").replace(".", "_")
    return f"{PORTAL_PATH}/request/{ident}/{token}"


class ShortcutsService(GObject.Object):
    """Binds the configured accelerators through the portal and re-emits them."""

    __gsignals__: ClassVar[dict] = {
        # a bound shortcut was pressed; payload is the config key ("toggle", ...)
        "activated": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        # binding finished: success flag, human readable status
        "bound": (GObject.SignalFlags.RUN_FIRST, None, (bool, str)),
    }

    def __init__(self, shortcuts: dict | None = None, enabled: bool = True):
        super().__init__()
        self.shortcuts = dict(shortcuts or {})
        self.enabled = bool(enabled)
        self.status = "Not started"
        self._conn: Gio.DBusConnection | None = None
        self._session = ""
        self._subs: list[int] = []
        self._pending_tokens: dict[str, str] = {}
        self._bound = False

    # -- lifecycle ---------------------------------------------------------

    @property
    def bound(self) -> bool:
        return self._bound

    def start(self) -> bool:
        """Ask the portal for a shortcut session. Returns True once attempted."""
        if not self.enabled:
            self._set_status(False, "Shortcuts disabled in settings")
            return False
        rows = shortcut_bindings(self.shortcuts)
        if not rows:
            self._set_status(False, "No shortcuts configured")
            return False
        if self._conn is not None:
            return True
        try:
            self._conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error as exc:
            logging.getLogger(__name__).info("No session bus for shortcuts: %s", exc)
            self._set_status(False, "No session bus")
            return False
        if not self._portal_available():
            self._set_status(False, "XDG portal not running")
            return False
        self._set_status(False, "Requesting shortcuts…")
        return self._create_session()

    def _portal_available(self) -> bool:
        try:
            res = self._conn.call_sync(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "NameHasOwner",
                GLib.Variant("(s)", (PORTAL_BUS,)),
                GLib.VariantType.new("(b)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            return bool(res.unpack()[0])
        except GLib.Error:
            return False

    def rebind(self, shortcuts: dict | None = None) -> None:
        """Drop the current session and request a fresh one (config changed)."""
        self.shortcuts = dict(shortcuts if shortcuts is not None else self.shortcuts)
        self._unsubscribe()
        self._pending_tokens.clear()
        self._close_session()
        self._bound = False
        if not self.enabled:
            self._set_status(False, "Shortcuts disabled in settings")
        elif self._conn is not None:
            self._create_session()
        else:
            self.start()

    def stop(self) -> None:
        self._close_session()
        self._unsubscribe()
        self._conn = None
        self._bound = False

    # -- portal plumbing ---------------------------------------------------

    def _subscribe(self, iface: str, member: str, path: str, cb) -> None:
        if self._conn is None:
            return
        self._subs.append(
            self._conn.signal_subscribe(
                PORTAL_BUS,
                iface,
                member,
                path,
                None,
                Gio.DBusSignalFlags.NONE,
                cb,
            )
        )

    def _unsubscribe(self) -> None:
        if self._conn is None:
            self._subs.clear()
            return
        for sub in self._subs:
            try:
                self._conn.signal_unsubscribe(sub)
            except GLib.Error:
                pass
        self._subs.clear()

    def _new_token(self, kind: str) -> str:
        token = f"ledgepill_{kind}_{secrets.token_hex(4)}"
        sender = self._conn.get_unique_name() if self._conn is not None else ""
        self._pending_tokens[token] = kind
        path = _request_path_for(sender, token)
        self._subscribe(REQUEST_IFACE, "Response", path, self._on_response)
        return token

    def _create_session(self) -> bool:
        if self._conn is None:
            return False
        token = self._new_token("session")
        options = {
            "handle_token": GLib.Variant("s", token),
            "session_handle_token": GLib.Variant(
                "s", f"ledgepill_{secrets.token_hex(4)}"
            ),
        }
        try:
            self._conn.call(
                PORTAL_BUS,
                PORTAL_PATH,
                GS_IFACE,
                "CreateSession",
                GLib.Variant("(a{sv})", (options,)),
                None,
                Gio.DBusCallFlags.NONE,
                -1,
                None,
                self._on_create_reply,
                token,
            )
        except GLib.Error as exc:
            logging.getLogger(__name__).info("GlobalShortcuts unavailable: %s", exc)
            self._set_status(False, "GlobalShortcuts unavailable")
            return False
        return True

    def _on_create_reply(self, conn, result, token):
        try:
            reply = conn.call_finish(result)
        except GLib.Error as exc:
            logging.getLogger(__name__).info("CreateSession failed: %s", exc)
            self._set_status(False, "GlobalShortcuts unavailable")
            return
        if self._conn is None:
            return
        handle = reply.unpack()[0] if reply is not None else ""
        if isinstance(handle, str) and handle and handle != self._expected_path(token):
            # Older portals answer on the handle they return instead.
            self._subscribe(REQUEST_IFACE, "Response", handle, self._on_response)

    def _expected_path(self, token: str) -> str:
        sender = self._conn.get_unique_name() if self._conn is not None else ""
        return _request_path_for(sender, token)

    def _on_response(self, _conn, sender, path, iface, member, params):
        if self._conn is None:
            return
        token = path.rsplit("/", 1)[-1]
        kind = self._pending_tokens.pop(token, "")
        if kind not in ("session", "bind"):
            return
        try:
            code, results = params.unpack()
        except (ValueError, TypeError):
            self._set_status(False, "Malformed portal response")
            return
        if code != 0:
            reason = "cancelled" if code == 1 else "unsupported by this desktop"
            self._set_status(False, f"Shortcuts {reason}")
            return
        if kind == "session":
            session = str(results.get("session_handle", "") or "")
            if not session:
                self._set_status(False, "Portal returned no session")
                return
            self._session = session
            self._bind_shortcuts()
        else:
            count = len(shortcut_bindings(self.shortcuts))
            self._set_status(True, f"{count} shortcut(s) bound via portal")

    def _bind_shortcuts(self) -> None:
        if self._conn is None or not self._session:
            return
        rows = shortcut_bindings(self.shortcuts)
        if not rows:
            self._set_status(False, "No valid shortcuts configured")
            return
        token = self._new_token("bind")
        entries = []
        for row in rows:
            props: dict[str, GLib.Variant] = {
                "description": GLib.Variant("s", row["description"])
            }
            if row["trigger"]:
                props["preferred_trigger"] = GLib.Variant("s", row["trigger"])
            entries.append((row["id"], props))
        options = {"handle_token": GLib.Variant("s", token)}
        try:
            self._conn.call(
                PORTAL_BUS,
                PORTAL_PATH,
                GS_IFACE,
                "BindShortcuts",
                GLib.Variant("(oa(sa{sv})sa{sv})", (self._session, entries, "", options)),
                None,
                Gio.DBusCallFlags.NONE,
                -1,
                None,
                self._on_bind_reply,
                None,
            )
        except GLib.Error as exc:
            logging.getLogger(__name__).info("BindShortcuts failed: %s", exc)
            self._set_status(False, "Shortcuts unsupported by this desktop")
            return
        # Activated arrives on the portal object path once binding succeeds
        self._subscribe_session_signals()

    def _on_bind_reply(self, conn, result, _user_data):
        try:
            conn.call_finish(result)
        except GLib.Error as exc:
            if self._conn is not None:
                logging.getLogger(__name__).info("BindShortcuts failed: %s", exc)
                self._set_status(False, "Shortcuts unsupported by this desktop")

    def _subscribe_session_signals(self) -> None:
        if self._conn is None or not self._session:
            return
        self._subscribe(GS_IFACE, "Activated", PORTAL_PATH, self._on_activated)

    def _on_activated(self, _conn, _sender, _path, _iface, _member, params):
        try:
            session, shortcut_id, _timestamp, _options = params.unpack()
        except (ValueError, TypeError):
            return
        if str(session or "") != self._session:
            return
        key = str(shortcut_id or "")
        if key in SHORTCUT_DESCRIPTIONS:
            self.emit("activated", key)

    def _close_session(self) -> None:
        session, self._session = self._session, ""
        if self._conn is None or not session:
            return
        try:
            self._conn.call_sync(
                PORTAL_BUS,
                session,
                SESSION_IFACE,
                "Close",
                None,
                None,
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
        except GLib.Error:
            pass

    def _set_status(self, ok: bool, message: str) -> None:
        bound = bool(ok)
        if self.status == message and self._bound == bound:
            return
        self._bound = bound
        self.status = message
        self.emit("bound", bound, message)
