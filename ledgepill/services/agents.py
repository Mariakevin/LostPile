"""Coding-agent sessions and blocking tool approvals.

Local CLI agents (Claude Code, Codex, Aider, ...) and editor plugins push
session state to the loopback webhook.  When an agent needs permission to run
a tool it POSTs to ``/agent/approval`` and blocks until the island answers, so
the hook behaves exactly like a terminal prompt — just answered from the notch.

Everything here is opt-in: nothing is stored on disk, the command text is only
kept in memory while a request is pending, and the UI hides it unless
``agent_show_commands`` is enabled.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import ClassVar

from gi.repository import GLib, GObject

VALID_STATES = ("idle", "active", "working", "attention", "done", "error")
MAX_SESSIONS = 24
SESSION_TTL_SEC = 30 * 60
MAX_TOOL_CHARS = 80
MAX_DETAIL_CHARS = 200
MAX_COMMAND_CHARS = 1000


def normalize_state(raw) -> str:
    state = str(raw or "").strip().lower()
    return state if state in VALID_STATES else "active"


def normalize_session_id(raw) -> str:
    """Session keys are opaque strings chosen by the agent hook."""
    return str(raw or "").strip()[:120]


class _Pending:
    __slots__ = (
        "token",
        "session",
        "agent",
        "project",
        "tool",
        "detail",
        "command",
        "created",
        "event",
        "decision",
    )

    def __init__(
        self,
        token: str,
        session: str,
        agent: str,
        project: str,
        tool: str,
        detail: str,
        command: str,
    ):
        self.token = token
        self.session = session
        self.agent = agent
        self.project = project
        self.tool = tool
        self.detail = detail
        self.command = command
        self.created = time.time()
        self.event = threading.Event()
        self.decision = ""


class AgentService(GObject.Object):
    """Tracks agent sessions and blocks on approval requests until answered."""

    __gsignals__: ClassVar[dict] = {
        # sessions changed (new event, finished, expired)
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        # a new approval request is waiting; payload is the request token
        "approval-requested": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        # an approval was answered or timed out: token, decision
        "approval-resolved": (GObject.SignalFlags.RUN_FIRST, None, (str, str)),
    }

    def __init__(
        self,
        approvals_enabled: bool = False,
        show_commands: bool = False,
        approval_timeout: int = 120,
    ):
        super().__init__()
        self.approvals_enabled = bool(approvals_enabled)
        self.show_commands = bool(show_commands)
        self.approval_timeout = max(10, min(600, int(approval_timeout)))
        self._sessions: dict[str, dict] = {}
        self._pending: dict[str, _Pending] = {}
        self._always_allow: set[tuple[str, str]] = set()
        self._lock = threading.Lock()
        self._notify_queued = False
        self._stopped = False

    # -- config ------------------------------------------------------------

    def apply_config(self, cfg: dict) -> None:
        release: list[_Pending] = []
        with self._lock:
            self.approvals_enabled = bool(cfg.get("agent_approvals", False))
            self.show_commands = bool(cfg.get("agent_show_commands", False))
            try:
                self.approval_timeout = max(
                    10, min(600, int(cfg.get("agent_approval_timeout", 120)))
                )
            except (TypeError, ValueError):
                self.approval_timeout = 120
            if not self.approvals_enabled and self._pending:
                release = list(self._pending.values())
                self._pending.clear()
        for entry in release:
            entry.decision = "deny"
            entry.event.set()
        self._notify()

    # -- session tracking ---------------------------------------------------

    def update(
        self,
        agent: str,
        state: str,
        message: str = "",
        session: str = "",
        project: str = "",
        tool: str = "",
    ) -> dict:
        """Record the latest state for one agent session."""
        sid = normalize_session_id(session) or f"{agent or 'Agent'}:default"
        clean_state = normalize_state(state)
        now = time.time()
        with self._lock:
            row = self._sessions.get(sid)
            if row is None:
                row = {
                    "session": sid,
                    "agent": str(agent or "Agent")[:MAX_TOOL_CHARS],
                    "project": "",
                    "state": "active",
                    "detail": "",
                    "tool": "",
                    "started": now,
                    "updated": now,
                }
                self._sessions[sid] = row
            row["agent"] = str(agent or row["agent"])[:MAX_TOOL_CHARS]
            row["state"] = clean_state
            row["updated"] = now
            if project:
                row["project"] = str(project)[:MAX_TOOL_CHARS]
            if tool:
                row["tool"] = str(tool)[:MAX_TOOL_CHARS]
            row["detail"] = str(message or "")[:MAX_DETAIL_CHARS]
            if clean_state in ("idle", "done", "error"):
                row["tool"] = ""
            snapshot = dict(row)
            self._prune_locked(now)
        self._notify()
        return snapshot

    def _prune_locked(self, now: float) -> None:
        stale = [
            sid
            for sid, row in self._sessions.items()
            if now - float(row.get("updated") or 0) > SESSION_TTL_SEC
        ]
        for sid in stale:
            self._sessions.pop(sid, None)
        if len(self._sessions) > MAX_SESSIONS:
            ordered = sorted(
                self._sessions.items(), key=lambda kv: kv[1].get("updated", 0)
            )
            for sid, _row in ordered[: len(self._sessions) - MAX_SESSIONS]:
                self._sessions.pop(sid, None)
        if self._always_allow:
            self._always_allow = {
                pair for pair in self._always_allow if pair[0] in self._sessions
            }

    def _pending_snapshot_locked(self) -> list[dict]:
        entries = sorted(
            (p for p in self._pending.values() if not p.decision),
            key=lambda p: p.created,
        )
        return [self._public(p, self.show_commands) for p in entries]

    def sessions(self) -> list[dict]:
        """Active sessions, most recently updated first."""
        with self._lock:
            rows = [dict(row) for row in self._sessions.values()]
            pending = self._pending_snapshot_locked()
        by_session: dict[str, str] = {}
        for req in pending:
            by_session.setdefault(req["session"], req["token"])
        for row in rows:
            row["approval"] = by_session.get(row["session"], "")
        rows.sort(
            key=lambda r: (bool(r["approval"]), r.get("updated", 0)), reverse=True
        )
        return rows

    def has_pending(self) -> bool:
        with self._lock:
            return any(not p.decision for p in self._pending.values())

    def clear_finished(self) -> None:
        with self._lock:
            done = [
                sid
                for sid, row in self._sessions.items()
                if row.get("state") in ("done", "error", "idle")
            ]
            for sid in done:
                self._sessions.pop(sid, None)
            if done and self._always_allow:
                done_set = set(done)
                self._always_allow = {
                    pair for pair in self._always_allow if pair[0] not in done_set
                }
        self._notify()

    def dismiss(self, session: str) -> None:
        sid = normalize_session_id(session)
        with self._lock:
            self._sessions.pop(sid, None)
            if sid and self._always_allow:
                self._always_allow = {
                    pair for pair in self._always_allow if pair[0] != sid
                }
        self._notify()

    def forget_always(self) -> None:
        with self._lock:
            self._always_allow.clear()

    # -- approvals ---------------------------------------------------------

    def pending_approvals(self) -> list[dict]:
        """Pending requests as plain dicts, oldest first."""
        with self._lock:
            return self._pending_snapshot_locked()

    @staticmethod
    def _public(entry: _Pending, show_commands: bool = False) -> dict:
        return {
            "token": entry.token,
            "session": entry.session,
            "agent": entry.agent,
            "project": entry.project,
            "tool": entry.tool,
            "detail": entry.detail,
            # command text is deliberately omitted unless the user opted in
            "command": entry.command if show_commands else "",
            "created": entry.created,
        }

    def request_approval(
        self,
        session: str = "",
        agent: str = "Agent",
        project: str = "",
        tool: str = "",
        detail: str = "",
        command: str = "",
    ) -> str | None:
        """Block the calling thread until the request is answered.

        Returns ``"allow"``, ``"deny"``, or ``"timeout"``.  Returns ``None``
        when approvals are disabled so the caller can answer 403.
        """
        raw_sid = normalize_session_id(session)
        sid = raw_sid or f"{agent or 'Agent'}:default"
        tool_s = str(tool or "").strip()[:MAX_TOOL_CHARS]
        token = uuid.uuid4().hex
        entry = _Pending(
            token,
            sid,
            str(agent or "Agent")[:MAX_TOOL_CHARS],
            str(project or "")[:MAX_TOOL_CHARS],
            tool_s,
            str(detail or "")[:MAX_DETAIL_CHARS],
            str(command or "")[:MAX_COMMAND_CHARS],
        )
        with self._lock:
            if self._stopped:
                return "deny"
            if not self.approvals_enabled:
                return None
            if tool_s and raw_sid and (raw_sid, tool_s) in self._always_allow:
                return "allow"
            timeout = self.approval_timeout
            self._pending[token] = entry
            self._remember_session_locked(entry)
        GLib.idle_add(self._announce, token)
        answered = entry.event.wait(timeout)
        decision = entry.decision if answered and entry.decision else "timeout"
        with self._lock:
            self._pending.pop(token, None)
            stopped = self._stopped
        if not stopped:
            GLib.idle_add(self._notify_resolved, token, decision)
        return decision

    def _remember_session_locked(self, entry: _Pending) -> None:
        """Surface the session immediately, before any /agent update lands."""
        now = time.time()
        row = self._sessions.get(entry.session)
        if row is None:
            self._sessions[entry.session] = {
                "session": entry.session,
                "agent": entry.agent,
                "project": entry.project,
                "state": "attention",
                "detail": entry.detail,
                "tool": entry.tool,
                "started": now,
                "updated": now,
            }
        else:
            row["state"] = "attention"
            row["updated"] = now
            if entry.project:
                row["project"] = entry.project
            row["tool"] = entry.tool
            if entry.detail:
                row["detail"] = entry.detail
        self._prune_locked(now)

    def resolve(self, token: str, decision: str, remember: bool = False) -> bool:
        """Answer a pending request from the UI thread."""
        if decision not in ("allow", "deny"):
            return False
        with self._lock:
            entry = self._pending.get(str(token or ""))
            if entry is None:
                return False
            explicit_session = not entry.session.endswith(":default")
            if remember and decision == "allow" and entry.tool and explicit_session:
                self._always_allow.add((entry.session, entry.tool))
            entry.decision = decision
        entry.event.set()
        return True

    def acknowledge(self, session: str, state: str = "done") -> bool:
        """Mark a finished/attention session as seen (used by the UI)."""
        sid = normalize_session_id(session)
        with self._lock:
            row = self._sessions.get(sid)
            if row is None:
                return False
            row["state"] = normalize_state(state)
            row["updated"] = time.time()
        self._notify()
        return True

    def stop(self) -> None:
        """Release any blocked hooks so agent CLIs do not hang on shutdown."""
        with self._lock:
            self._stopped = True
            entries = list(self._pending.values())
            self._pending.clear()
        for entry in entries:
            entry.decision = "deny"
            entry.event.set()

    # -- signals -----------------------------------------------------------

    def _announce(self, token: str) -> bool:
        if self._stopped:
            return GLib.SOURCE_REMOVE
        self.emit("changed")
        self.emit("approval-requested", token)
        return GLib.SOURCE_REMOVE

    def _notify_resolved(self, token: str, decision: str) -> bool:
        if self._stopped:
            return GLib.SOURCE_REMOVE
        self.emit("approval-resolved", token, decision)
        self.emit("changed")
        return GLib.SOURCE_REMOVE

    def _notify(self) -> None:
        """Coalesce 'changed' emissions into one idle callback."""
        with self._lock:
            if self._stopped or self._notify_queued:
                return
            self._notify_queued = True
        GLib.idle_add(self._flush_notify)

    def _flush_notify(self) -> bool:
        with self._lock:
            self._notify_queued = False
            if self._stopped:
                return GLib.SOURCE_REMOVE
        self.emit("changed")
        return GLib.SOURCE_REMOVE
