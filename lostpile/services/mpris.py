"""Event-driven MPRIS2 D-Bus client with safe album-art caching."""

from __future__ import annotations

import hashlib
import http.client
import ipaddress
import os
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from gi.repository import Gio, GLib

from lostpile.core.config import cache_dir
from lostpile.services.accent import extract_artwork_accent

_DBUS_NAME = "org.freedesktop.DBus"
_DBUS_PATH = "/org/freedesktop/DBus"
_MPRIS_PREFIX = "org.mpris.MediaPlayer2."
_MPRIS_PATH = "/org/mpris/MediaPlayer2"
_PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
_PROPS_IFACE = "org.freedesktop.DBus.Properties"
_MAX_ART_BYTES = 5 * 1024 * 1024
_MAX_ART_FILES = 32
_MAX_MEM_CACHE = 64


def _has_valid_track_id(track_id: str) -> bool:
    """Return True if ``track_id`` is a usable non-NoTrack D-Bus object path."""
    return bool(track_id and track_id.startswith("/") and not track_id.endswith("/NoTrack"))


def _remember(cache: dict[str, str], key: str, value: str, limit: int = _MAX_MEM_CACHE) -> None:
    if key not in cache and len(cache) >= limit:
        cache.pop(next(iter(cache)), None)
    cache[key] = value


@dataclass(frozen=True)
class TrackState:
    """Normalized active player snapshot."""

    bus_name: str
    title: str
    artist: str = ""
    album: str = ""
    art_path: str = ""
    art_accent: str = ""
    length_us: int = 0
    track_id: str = ""
    playing: bool = False
    can_next: bool = True
    can_prev: bool = True
    can_seek: bool = False


def parse_mpris_metadata(meta: dict | object) -> tuple[str, str, str, str]:
    """Extract ``(title, artist, album, art_url)`` from an MPRIS metadata dict."""
    if not isinstance(meta, dict):
        return "", "", "", ""
    title = str(meta.get("xesam:title") or "").strip()
    raw_artist = meta.get("xesam:artist")
    if isinstance(raw_artist, (list, tuple)):
        artist = ", ".join(str(a).strip() for a in raw_artist if str(a).strip())
    else:
        artist = str(raw_artist or "").strip()
    album = str(meta.get("xesam:album") or "").strip()
    art_url = str(meta.get("mpris:artUrl") or "").strip()
    return title, artist, album, art_url


def parse_track_timing(meta: dict | object) -> tuple[int, str]:
    """Extract ``(length_us, track_id)`` from an MPRIS metadata dict."""
    if not isinstance(meta, dict):
        return 0, ""
    try:
        length_us = max(0, int(meta.get("mpris:length") or 0))
    except (TypeError, ValueError):
        length_us = 0
    track_id = str(meta.get("mpris:trackid") or "").strip()
    return length_us, track_id


def elect_player(players: dict[str, dict]) -> tuple[str, dict] | None:
    """Prefer Playing > Paused > Stopped with non-empty title."""
    best: tuple[int, str, dict] | None = None
    rank = {"Playing": 3, "Paused": 2, "Stopped": 1}
    for name in sorted(players):
        info = players[name]
        status = info.get("status", "Stopped")
        title = info.get("title", "")
        if not title and status != "Playing":
            continue
        score = rank.get(status, 0) * 10 + (1 if title else 0)
        if best is None or score > best[0]:
            best = (score, name, info)
    return (best[1], best[2]) if best else None


def _is_public_http_host(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname
    if host.lower() in ("localhost", "localhost.localdomain"):
        return False
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    for info in infos:
        addr = info[4][0].split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return False
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def _prune_art_cache(directory: Path) -> None:
    try:
        files = sorted(
            (p for p in directory.iterdir() if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for stale in files[_MAX_ART_FILES:]:
            stale.unlink(missing_ok=True)
    except OSError:
        pass


class _SafeArtRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _is_public_http_host(newurl):
            raise urllib.error.URLError("blocked non-public redirect target")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_ART_OPENER = urllib.request.build_opener(_SafeArtRedirect())


class MprisService:
    """Watches MPRIS2 session-bus players without polling."""

    def __init__(self, on_change: Callable[[TrackState | None], None]):
        self._on_change = on_change
        self._bus: Gio.DBusConnection | None = None
        self._sub_ids: list[int] = []
        self._players: dict[str, dict] = {}
        self._art_cache: dict[str, str] = {}
        self._art_accents: dict[str, str] = {}
        self._art_inflight: set[str] = set()
        self._accent_inflight: set[str] = set()
        self._active_name: str = ""
        self._stopped = True
        self._gen = 0

    @property
    def active_name(self) -> str:
        return self._active_name

    def start(self) -> None:
        if not self._stopped:
            return
        self._stopped = False
        self._gen += 1
        gen = self._gen
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return
        if self._stopped or gen != self._gen:
            return
        self._bus = bus

        self._sub_ids.append(
            bus.signal_subscribe(
                _DBUS_NAME,
                _DBUS_NAME,
                "NameOwnerChanged",
                _DBUS_PATH,
                None,
                Gio.DBusSignalFlags.NONE,
                self._on_name_owner_changed,
            )
        )
        self._sub_ids.append(
            bus.signal_subscribe(
                None,
                _PROPS_IFACE,
                "PropertiesChanged",
                _MPRIS_PATH,
                _PLAYER_IFACE,
                Gio.DBusSignalFlags.NONE,
                self._on_props_changed,
            )
        )

        bus.call(
            _DBUS_NAME,
            _DBUS_PATH,
            _DBUS_NAME,
            "ListNames",
            None,
            GLib.VariantType.new("(as)"),
            Gio.DBusCallFlags.NONE,
            2000,
            None,
            lambda conn, res: self._on_list_names(conn, res, gen),
        )

    def stop(self) -> None:
        self._stopped = True
        self._gen += 1
        if self._bus is not None:
            for sid in self._sub_ids:
                self._bus.signal_unsubscribe(sid)
        self._sub_ids.clear()
        self._bus = None
        self._players.clear()
        self._art_inflight.clear()
        self._accent_inflight.clear()
        self._active_name = ""

    def play_pause(self) -> None:
        self._call_player("PlayPause")

    def next(self) -> None:
        self._call_player("Next")

    def previous(self) -> None:
        self._call_player("Previous")

    def get_position(self, callback: Callable[[int], None]) -> None:
        """Query current player position in microseconds asynchronously."""
        if self._bus is None or not self._active_name or self._stopped:
            return
        bus_name = self._active_name
        gen = self._gen
        self._bus.call(
            bus_name,
            _MPRIS_PATH,
            _PROPS_IFACE,
            "Get",
            GLib.Variant("(ss)", (_PLAYER_IFACE, "Position")),
            GLib.VariantType.new("(v)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, res: self._on_position_res(conn, res, bus_name, gen, callback),
        )

    def _on_position_res(
        self,
        conn: Gio.DBusConnection,
        res,
        bus_name: str,
        gen: int,
        callback: Callable[[int], None],
    ) -> None:
        if self._stopped or gen != self._gen or bus_name != self._active_name:
            return
        try:
            pos = int(conn.call_finish(res).unpack()[0])
        except (GLib.Error, TypeError, ValueError):
            return
        callback(max(0, pos))

    def seek_to(self, track_id: str, position_us: int, current_pos_us: int = 0) -> None:
        """Seek active player via SetPosition or Seek(offset) fallback for browsers."""
        if self._bus is None or not self._active_name or self._stopped:
            return
        target_us = max(0, int(position_us))
        if _has_valid_track_id(track_id):
            try:
                args = GLib.Variant("(ox)", (track_id, target_us))
            except (TypeError, ValueError, GLib.Error):
                return
            method = "SetPosition"
        else:
            offset_us = target_us - max(0, int(current_pos_us))
            try:
                args = GLib.Variant("(x)", (offset_us,))
            except (TypeError, ValueError, GLib.Error):
                return
            method = "Seek"
        self._bus.call(
            self._active_name,
            _MPRIS_PATH,
            _PLAYER_IFACE,
            method,
            args,
            None,
            Gio.DBusCallFlags.NONE,
            1500,
            None,
            None,
        )

    def _call_player(self, method: str) -> None:
        if self._bus is None or not self._active_name or self._stopped:
            return
        self._bus.call(
            self._active_name,
            _MPRIS_PATH,
            _PLAYER_IFACE,
            method,
            None,
            None,
            Gio.DBusCallFlags.NONE,
            1500,
            None,
            None,
        )

    def _on_list_names(self, conn: Gio.DBusConnection, res, gen: int) -> None:
        if self._stopped or gen != self._gen:
            return
        try:
            variant = conn.call_finish(res)
            names = variant.unpack()[0]
        except GLib.Error:
            return
        for name in names:
            if name.startswith(_MPRIS_PREFIX):
                self._fetch_player(name)

    def _on_name_owner_changed(
        self, _conn, _sender, _path, _iface, _signal, params
    ) -> None:
        if self._stopped:
            return
        name, _old_owner, new_owner = params.unpack()
        if not name.startswith(_MPRIS_PREFIX):
            return
        if new_owner:
            self._fetch_player(name)
        else:
            if self._players.pop(name, None) is not None:
                self._emit_active()

    def _on_props_changed(
        self, _conn, sender, _path, _iface, _signal, params
    ) -> None:
        if self._stopped or not sender:
            return
        iface, changed, _invalidated = params.unpack()
        if iface != _PLAYER_IFACE or not isinstance(changed, dict):
            return
        if sender not in self._players:
            self._fetch_player(sender)
            return
        self._merge_props(sender, changed)

    def _fetch_player(self, bus_name: str) -> None:
        if self._bus is None or self._stopped:
            return
        gen = self._gen
        self._bus.call(
            bus_name,
            _MPRIS_PATH,
            _PROPS_IFACE,
            "GetAll",
            GLib.Variant("(s)", (_PLAYER_IFACE,)),
            GLib.VariantType.new("(a{sv})"),
            Gio.DBusCallFlags.NONE,
            1500,
            None,
            lambda conn, res: self._on_get_all(conn, res, bus_name, gen),
        )

    def _on_get_all(self, conn: Gio.DBusConnection, res, bus_name: str, gen: int) -> None:
        if self._stopped or gen != self._gen:
            return
        try:
            props = conn.call_finish(res).unpack()[0]
        except GLib.Error:
            return
        if isinstance(props, dict):
            self._players.setdefault(bus_name, {})
            self._merge_props(bus_name, props)

    def _merge_props(self, bus_name: str, props: dict) -> None:
        entry = self._players.setdefault(bus_name, {})
        if "PlaybackStatus" in props:
            entry["status"] = str(props["PlaybackStatus"])
        if "Metadata" in props:
            title, artist, album, art_url = parse_mpris_metadata(props["Metadata"])
            length_us, track_id = parse_track_timing(props["Metadata"])
            entry["title"] = title
            entry["artist"] = artist
            entry["album"] = album
            entry["art_url"] = art_url
            entry["length_us"] = length_us
            entry["track_id"] = track_id
        if "CanGoNext" in props:
            entry["can_next"] = bool(props["CanGoNext"])
        if "CanGoPrevious" in props:
            entry["can_prev"] = bool(props["CanGoPrevious"])
        if "CanSeek" in props:
            entry["can_seek"] = bool(props["CanSeek"])

        art_url = entry.get("art_url", "")
        if art_url:
            self._resolve_art(art_url)
        self._emit_active()

    def _resolve_art(self, art_url: str) -> str:
        if art_url.startswith("file://"):
            path = urllib.parse.unquote(urllib.parse.urlparse(art_url).path)
            return path if path and os.path.isfile(path) else ""
        if art_url in self._art_cache:
            path = self._art_cache[art_url]
            if os.path.isfile(path):
                return path
            self._art_cache.pop(art_url, None)
        if not art_url.startswith(("http://", "https://")) or art_url in self._art_inflight:
            return ""

        self._art_inflight.add(art_url)
        gen = self._gen

        def _worker() -> None:
            saved = ""
            accent = ""
            try:
                if _is_public_http_host(art_url):
                    req = urllib.request.Request(
                        art_url, headers={"User-Agent": "LostPile/1.0"}
                    )
                    with _ART_OPENER.open(req, timeout=4.0) as resp:
                        data = resp.read(_MAX_ART_BYTES + 1)
                    if data and len(data) <= _MAX_ART_BYTES:
                        art_dir = cache_dir() / "art"
                        art_dir.mkdir(parents=True, exist_ok=True)
                        digest = hashlib.sha256(art_url.encode("utf-8")).hexdigest()[:24]
                        target = art_dir / f"{digest}.img"
                        tmp = art_dir / f".{digest}.tmp"
                        tmp.write_bytes(data)
                        os.replace(tmp, target)
                        _prune_art_cache(art_dir)
                        saved = str(target)
                        accent = extract_artwork_accent(saved) or ""
            except (OSError, ValueError, http.client.HTTPException):
                saved = ""
                accent = ""
            finally:
                GLib.idle_add(self._finish_art, art_url, saved, gen, accent)

        threading.Thread(target=_worker, daemon=True, name="lostpile-art").start()
        return ""

    def _finish_art(
        self, art_url: str, saved_path: str, gen: int, art_accent: str = ""
    ) -> bool:
        self._art_inflight.discard(art_url)
        if saved_path:
            _remember(self._art_cache, art_url, saved_path)
            if art_accent:
                _remember(self._art_accents, saved_path, art_accent)
        if not self._stopped and gen == self._gen and saved_path:
            self._emit_active()
        return False

    def _resolve_accent_async(self, art_path: str) -> None:
        if art_path in self._art_accents or art_path in self._accent_inflight:
            return
        self._accent_inflight.add(art_path)
        gen = self._gen

        def _worker() -> None:
            accent = ""
            try:
                accent = extract_artwork_accent(art_path) or ""
            finally:
                GLib.idle_add(self._finish_accent, art_path, accent, gen)

        threading.Thread(target=_worker, daemon=True, name="lostpile-accent").start()

    def _finish_accent(self, art_path: str, accent: str, gen: int) -> bool:
        self._accent_inflight.discard(art_path)
        _remember(self._art_accents, art_path, accent)
        if not self._stopped and gen == self._gen and accent:
            self._emit_active()
        return False

    def _emit_active(self) -> None:
        elected = elect_player(self._players)
        if elected is None:
            self._active_name = ""
            self._on_change(None)
            return

        bus_name, info = elected
        self._active_name = bus_name
        art_url = info.get("art_url", "")
        art_path = ""
        if art_url.startswith("file://"):
            cand = urllib.parse.unquote(urllib.parse.urlparse(art_url).path)
            if cand and os.path.isfile(cand):
                art_path = cand
        elif art_url in self._art_cache:
            cand = self._art_cache[art_url]
            if os.path.isfile(cand):
                art_path = cand
            else:
                self._art_cache.pop(art_url, None)

        art_accent = ""
        if art_path:
            if art_path in self._art_accents:
                art_accent = self._art_accents[art_path]
            else:
                self._resolve_accent_async(art_path)

        self._on_change(
            TrackState(
                bus_name=bus_name,
                title=info.get("title") or "Playing",
                artist=info.get("artist", ""),
                album=info.get("album", ""),
                art_path=art_path,
                art_accent=art_accent,
                length_us=int(info.get("length_us", 0) or 0),
                track_id=str(info.get("track_id", "")),
                playing=info.get("status") == "Playing",
                can_next=bool(info.get("can_next", True)),
                can_prev=bool(info.get("can_prev", True)),
                can_seek=bool(info.get("can_seek", False)),
            )
        )
