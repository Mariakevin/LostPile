"""Event-driven UPower system-bus battery watcher."""

from __future__ import annotations

from collections.abc import Callable

from gi.repository import Gio, GLib

_UPOWER_BUS = "org.freedesktop.UPower"
_UPOWER_DISPLAY = "/org/freedesktop/UPower/devices/DisplayDevice"
_UPOWER_DEV_IFACE = "org.freedesktop.UPower.Device"
_PROPS_IFACE = "org.freedesktop.DBus.Properties"

# UPower Device State constants: 1 = Charging, 4 = Fully Charged, 5 = Pending Charge
_CHARGING_STATES = {1, 4, 5}


def parse_upower_props(props: dict | object) -> tuple[float, bool, bool] | None:
    """Return ``(percent, charging, present)`` from UPower properties, or None."""
    if not isinstance(props, dict):
        return None
    present = bool(props.get("IsPresent", True))
    pct = props.get("Percentage")
    state = props.get("State")
    if pct is None:
        return None
    try:
        percent = max(0.0, min(100.0, float(pct)))
    except (TypeError, ValueError):
        return None
    charging = int(state) in _CHARGING_STATES if state is not None else False
    return percent, charging, present


class PowerService:
    """Listens to UPower DisplayDevice changes on the system D-Bus."""

    def __init__(self, on_change: Callable[[float, bool, bool], None]):
        """``on_change(percent, charging, should_peek)``."""
        self._on_change = on_change
        self._bus: Gio.DBusConnection | None = None
        self._sub_id = 0
        self._stopped = True
        self._gen = 0
        self._present = False
        self._percent = -1.0
        self._charging = False
        self._warned_low = False

    def start(self) -> None:
        if not self._stopped:
            return
        self._stopped = False
        self._gen += 1
        gen = self._gen
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            return
        if self._stopped or gen != self._gen:
            return
        self._bus = bus
        self._sub_id = bus.signal_subscribe(
            _UPOWER_BUS,
            _PROPS_IFACE,
            "PropertiesChanged",
            _UPOWER_DISPLAY,
            _UPOWER_DEV_IFACE,
            Gio.DBusSignalFlags.NONE,
            self._on_props_changed,
        )
        bus.call(
            _UPOWER_BUS,
            _UPOWER_DISPLAY,
            _PROPS_IFACE,
            "GetAll",
            GLib.Variant("(s)", (_UPOWER_DEV_IFACE,)),
            GLib.VariantType.new("(a{sv})"),
            Gio.DBusCallFlags.NONE,
            2000,
            None,
            lambda conn, res: self._on_get_all(conn, res, gen),
        )

    def stop(self) -> None:
        self._stopped = True
        self._gen += 1
        if self._bus is not None and self._sub_id:
            self._bus.signal_unsubscribe(self._sub_id)
        self._sub_id = 0
        self._bus = None
        self._present = False
        self._percent = -1.0
        self._charging = False
        self._warned_low = False

    def _on_get_all(self, conn: Gio.DBusConnection, res, gen: int) -> None:
        if self._stopped or gen != self._gen:
            return
        try:
            props = conn.call_finish(res).unpack()[0]
        except GLib.Error:
            return
        self._apply(props, initial=True)

    def _on_props_changed(self, _conn, _sender, _path, _iface, _signal, params) -> None:
        if self._stopped:
            return
        try:
            iface, changed, _inv = params.unpack()
        except (GLib.Error, TypeError, ValueError):
            return
        if iface == _UPOWER_DEV_IFACE and isinstance(changed, dict):
            self._apply(changed, initial=False)

    def _apply(self, changed: dict, initial: bool) -> None:
        present = bool(changed.get("IsPresent", self._present if not initial else True))
        if not present:
            had_battery = self._present or self._percent >= 0
            self._present = False
            self._percent = -1.0
            self._charging = False
            self._warned_low = False
            if initial or had_battery:
                self._on_change(-1.0, False, False)
            return
        merged = {
            "IsPresent": present,
            "Percentage": changed.get("Percentage", self._percent if self._percent >= 0 else None),
            "State": changed.get("State", 1 if self._charging else 2),
        }
        parsed = parse_upower_props(merged)
        if parsed is None:
            return
        percent, charging, _ = parsed

        was_initialized = self._percent >= 0
        charge_changed = was_initialized and charging != self._charging
        low_crossed = (
            was_initialized and not charging and percent <= 20.0 and not self._warned_low
        )
        if charging or percent > 25.0:
            self._warned_low = False
        elif low_crossed:
            self._warned_low = True

        self._present = True
        self._percent = percent
        self._charging = charging
        should_peek = not initial and (charge_changed or low_crossed)
        self._on_change(percent, charging, should_peek)
