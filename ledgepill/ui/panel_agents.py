"""Coding-agent session panel: live status plus in-island tool approvals."""

from __future__ import annotations

from gi.repository import Gtk, Pango

from ledgepill.ui.panel_shared import (
    _badge,
    _clear_children,
    _icon_btn,
    _section_title,
)

_STATE_LABELS = {
    "idle": "idle",
    "active": "running",
    "working": "working",
    "attention": "needs you",
    "done": "done",
    "error": "failed",
}

_STATE_ICONS = {
    "idle": "media-playback-pause-symbolic",
    "active": "media-playback-start-symbolic",
    "working": "process-working-symbolic",
    "attention": "dialog-warning-symbolic",
    "done": "emblem-ok-symbolic",
    "error": "dialog-error-symbolic",
}


def _shorten(text: str, limit: int) -> str:
    clean = " ".join(str(text or "").split())
    return clean if len(clean) <= limit else clean[: limit - 1] + "…"


class AgentsPanel(Gtk.Box):
    """Shows one row per agent session and blocks on approval requests."""

    def __init__(self, service, on_settings=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add_css_class("section-card")
        self.add_css_class("agents-panel")
        self.service = service
        self.on_settings = on_settings
        self._snap: tuple = ()
        self.set_visible(False)

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        icon = Gtk.Image.new_from_icon_name("utilities-terminal-symbolic")
        icon.set_pixel_size(13)
        icon.add_css_class("dock-tile-icon")
        title = _section_title("Coding agents")
        title.set_hexpand(True)
        self.badge = _badge("0")
        self.clear_btn = Gtk.Button(label="Clear")
        self.clear_btn.add_css_class("list-clear-btn")
        self.clear_btn.set_tooltip_text("Remove finished sessions")
        self.clear_btn.connect("clicked", lambda *_: service.clear_finished())
        head.append(icon)
        head.append(title)
        head.append(self.badge)
        head.append(self.clear_btn)
        self.append(head)

        self.list = Gtk.ListBox()
        self.list.add_css_class("island-list")
        self.list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.append(self.list)

        self._changed_id = (
            service.connect("changed", lambda *_: self.refresh())
            if service is not None
            else 0
        )
        self.connect("destroy", self._on_destroy)
        self.refresh()

    def _on_destroy(self, *_):
        if self.service is not None and self._changed_id:
            self.service.disconnect(self._changed_id)
            self._changed_id = 0

    # -- rendering ---------------------------------------------------------

    def refresh(self):
        rows = self.service.sessions() if self.service is not None else []
        pending_list = (
            self.service.pending_approvals() if self.service is not None else []
        ) or []
        pending = {req["token"]: req for req in pending_list}
        snap = tuple(
            (
                row.get("session", ""),
                row.get("state", ""),
                row.get("agent", ""),
                row.get("project", ""),
                row.get("detail", ""),
                row.get("approval", ""),
                pending.get(row.get("approval", ""), {}).get("tool", ""),
                pending.get(row.get("approval", ""), {}).get("command", ""),
            )
            for row in rows
        )
        self.set_visible(bool(rows))
        if snap == self._snap:
            return
        self._snap = snap
        any_pending = any(row.get("approval") for row in rows)
        self.badge.set_label(str(len(rows)))
        if any_pending:
            self.badge.add_css_class("section-badge--accent")
        else:
            self.badge.remove_css_class("section-badge--accent")
        _clear_children(self.list)
        for row in rows:
            self.list.append(self._build_row(row, pending.get(row.get("approval", ""))))

    def _build_row(self, session: dict, request: dict | None) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row.set_activatable(False)
        state = str(session.get("state") or "active")
        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        outer.add_css_class("agent-row")
        if request is not None:
            outer.add_css_class("agent-row--attention")

        ico = Gtk.Image.new_from_icon_name(
            _STATE_ICONS.get(state, "utilities-terminal-symbolic")
        )
        ico.set_pixel_size(14)
        ico.set_valign(Gtk.Align.START)
        ico.add_css_class(f"agent-state--{state}")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        name = _shorten(session.get("agent") or "Agent", 32)
        project = _shorten(session.get("project") or "", 28)
        name_lbl = Gtk.Label(label=name, xalign=0, hexpand=True)
        name_lbl.add_css_class("list-title")
        name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        top.append(name_lbl)
        if project:
            proj_lbl = Gtk.Label(label=project, xalign=1)
            proj_lbl.add_css_class("tile-sub")
            proj_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            top.append(proj_lbl)
        state_lbl = Gtk.Label(label=_STATE_LABELS.get(state, state))
        state_lbl.add_css_class("section-badge")
        top.append(state_lbl)
        box.append(top)

        detail = session.get("detail") or ""
        if request is not None:
            tool = request.get("tool") or "tool"
            summary = request.get("detail") or detail or "wants to run a tool"
            detail = f"Allow {tool}? {summary}"
        if detail:
            detail_lbl = Gtk.Label(label=_shorten(detail, 160), xalign=0)
            detail_lbl.add_css_class("list-sub")
            detail_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            detail_lbl.set_wrap(False)
            detail_lbl.set_max_width_chars(60)
            box.append(detail_lbl)

        command = (request or {}).get("command") or ""
        if command:
            cmd_lbl = Gtk.Label(label=_shorten(command, 200), xalign=0)
            cmd_lbl.add_css_class("agent-command")
            cmd_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            cmd_lbl.set_selectable(True)
            box.append(cmd_lbl)

        outer.append(ico)
        outer.append(box)

        if request is not None:
            token = request.get("token", "")
            actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            actions.set_valign(Gtk.Align.CENTER)
            allow = Gtk.Button(label="Allow")
            allow.add_css_class("agent-approve-btn")
            allow.connect(
                "clicked",
                lambda *_, t=token: self.service.resolve(t, "allow", remember=False),
            )
            always = _icon_btn(
                "emblem-ok-symbolic", "Allow every time this tool is used in this session"
            )
            always.connect(
                "clicked",
                lambda *_, t=token: self.service.resolve(t, "allow", remember=True),
            )
            deny = Gtk.Button(label="Deny")
            deny.add_css_class("agent-deny-btn")
            deny.connect(
                "clicked", lambda *_, t=token: self.service.resolve(t, "deny")
            )
            actions.append(allow)
            actions.append(always)
            actions.append(deny)
            outer.append(actions)
        else:
            rm = _icon_btn("window-close-symbolic", "Forget this session")
            rm.set_valign(Gtk.Align.CENTER)
            rm.connect(
                "clicked",
                lambda *_, s=session.get("session", ""): self.service.dismiss(s),
            )
            outer.append(rm)

        row.set_child(outer)
        return row
