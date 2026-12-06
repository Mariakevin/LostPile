#!/usr/bin/env python3
"""Claude Code PreToolUse hook: ask the LedgePill island for permission.

Install by pointing a ``PreToolUse`` hook at this file (see the README).  The
hook receives Claude Code's hook JSON on stdin, forwards it to the island's
loopback endpoint, and answers in Claude Code's permission format.  Whenever
the island cannot answer it falls back to ``ask`` so the terminal prompt still
works and nothing gets silently approved.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

# The app allows approvals to wait up to 600 seconds. Leave a small margin for
# the HTTP response after the server-side approval timer expires.
TIMEOUT_SEC = 610


def emit(decision: str, reason: str) -> int:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    return 0


def read_token() -> str:
    data_home = os.environ.get(
        "XDG_DATA_HOME", os.path.expanduser("~/.local/share")
    )
    path = os.path.join(data_home, "ledge-pill", "webhook-token")
    try:
        with open(path, encoding="ascii") as fh:
            return fh.read(256).strip()
    except OSError:
        return ""


def build_request(payload: dict, token: str) -> urllib.request.Request:
    tool_input = payload.get("tool_input")
    command = ""
    if isinstance(tool_input, dict):
        command = str(
            tool_input.get("command")
            or tool_input.get("file_path")
            or tool_input.get("path")
            or ""
        )
    try:
        project = os.path.basename(os.getcwd())
    except OSError:
        project = ""
    body = json.dumps(
        {
            "agent": "Claude Code",
            "session": str(payload.get("session_id") or "")[:120],
            "project": project,
            "tool": str(payload.get("tool_name") or "tool")[:80],
            "detail": command[:200],
            "command": command[:1000],
        }
    ).encode("utf-8")
    raw_port = os.environ.get("LEDGEPILL_PORT", "17334") or "17334"
    try:
        port = max(1024, min(65535, int(raw_port)))
    except ValueError:
        port = 17334
    return urllib.request.Request(
        f"http://127.0.0.1:{port}/agent/approval",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    token = read_token()
    if not token:
        return emit("ask", "LedgePill webhook token not found")
    try:
        with urllib.request.urlopen(
            build_request(payload, token), timeout=TIMEOUT_SEC
        ) as resp:
            result = json.load(resp)
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            return emit("ask", "LedgePill approvals are disabled")
        return emit("ask", f"LedgePill returned HTTP {exc.code}")
    except (urllib.error.URLError, OSError, ValueError):
        return emit("ask", "LedgePill is not running")
    decision = str(result.get("decision", "")) if isinstance(result, dict) else ""
    if decision == "allow":
        return emit("allow", "Approved in LedgePill")
    if decision == "deny":
        return emit("deny", "Denied in LedgePill")
    return emit("ask", "LedgePill approval timed out")


if __name__ == "__main__":
    raise SystemExit(main())
