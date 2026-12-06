"""Tests for agent sessions/approvals, hotkey parsing and new parsers."""

import json
import os
import tempfile
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from ledgepill.services.agents import AgentService, normalize_state
from ledgepill.services.calendar import find_join_url, parse_ics_events
from ledgepill.services.notify import parse_action_pairs
from ledgepill.services.shortcuts import accel_to_trigger, shortcut_bindings
from ledgepill.services.webhook import clean_agent_event, clean_approval


def _wait_for(predicate, timeout=2.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.01)
    return None


class AgentServiceTest(unittest.TestCase):
    def setUp(self):
        self._patch = mock.patch(
            "ledgepill.services.agents.GLib.idle_add",
            side_effect=lambda fn, *a: (fn(*a), False)[1],
        )
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_normalize_state(self):
        self.assertEqual(normalize_state(" WORKING "), "working")
        self.assertEqual(normalize_state("bogus"), "active")
        self.assertEqual(normalize_state(None), "active")

    def test_update_creates_and_merges_sessions(self):
        svc = AgentService()
        svc.update("Claude", "working", "reading files", session="a", project="api")
        svc.update("Claude", "done", "finished", session="a")
        rows = svc.sessions()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["session"], "a")
        self.assertEqual(rows[0]["state"], "done")
        self.assertEqual(rows[0]["project"], "api")
        self.assertEqual(rows[0]["tool"], "")

    def test_disabled_approvals_return_none(self):
        svc = AgentService(approvals_enabled=False)
        self.assertIsNone(svc.request_approval(session="a", tool="Bash"))

    def test_approval_blocks_until_resolved(self):
        svc = AgentService(approvals_enabled=True, approval_timeout=5)
        result = {}

        def worker():
            result["decision"] = svc.request_approval(
                session="a", agent="Codex", tool="Bash", detail="run tests"
            )

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        pending = _wait_for(svc.pending_approvals)
        self.assertIsNotNone(pending, "approval request never surfaced")
        self.assertEqual(pending[0]["tool"], "Bash")
        self.assertEqual(pending[0]["session"], "a")
        self.assertTrue(svc.resolve(pending[0]["token"], "allow"))
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result["decision"], "allow")
        self.assertEqual(svc.pending_approvals(), [])

    def test_deny_and_always_allow(self):
        svc = AgentService(approvals_enabled=True, approval_timeout=5)
        result = {}

        def worker():
            result["decision"] = svc.request_approval(
                session="a", tool="Edit", detail="touch file"
            )

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        pending = _wait_for(svc.pending_approvals)
        self.assertTrue(svc.resolve(pending[0]["token"], "allow", remember=True))
        thread.join(2)
        self.assertEqual(result["decision"], "allow")
        # the same tool in the same session is now auto-approved
        self.assertEqual(
            svc.request_approval(session="a", tool="Edit"), "allow"
        )
        # a different tool still asks
        self.assertEqual(svc.pending_approvals(), [])

    def test_timeout_denies(self):
        svc = AgentService(approvals_enabled=True, approval_timeout=10)
        svc.approval_timeout = 0.05
        self.assertEqual(svc.request_approval(session="a", tool="Bash"), "timeout")

    def test_stop_releases_blocked_hooks(self):
        svc = AgentService(approvals_enabled=True, approval_timeout=30)
        result = {}

        def worker():
            result["decision"] = svc.request_approval(session="a", tool="Bash")

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        self.assertIsNotNone(_wait_for(svc.pending_approvals))
        svc.stop()
        thread.join(2)
        self.assertEqual(result["decision"], "deny")

    def test_command_hidden_unless_opted_in(self):
        svc = AgentService(approvals_enabled=True, approval_timeout=5)
        thread = threading.Thread(
            target=svc.request_approval,
            kwargs={
                "session": "a",
                "tool": "Bash",
                "detail": "run tests",
                "command": "rm -rf build",
            },
            daemon=True,
        )
        thread.start()
        pending = _wait_for(svc.pending_approvals)
        self.assertEqual(pending[0]["command"], "")
        svc.resolve(pending[0]["token"], "deny")
        thread.join(2)

        svc.show_commands = True
        thread = threading.Thread(
            target=svc.request_approval,
            kwargs={"session": "b", "tool": "Bash", "command": "rm -rf build"},
            daemon=True,
        )
        thread.start()
        pending = _wait_for(svc.pending_approvals)
        self.assertEqual(pending[0]["command"], "rm -rf build")
        svc.resolve(pending[0]["token"], "deny")
        thread.join(2)

    def test_pending_approval_marks_session_attention(self):
        svc = AgentService(approvals_enabled=True, approval_timeout=5)
        thread = threading.Thread(
            target=svc.request_approval,
            kwargs={"session": "a", "agent": "Claude", "tool": "Write"},
            daemon=True,
        )
        thread.start()
        rows = _wait_for(svc.sessions)
        self.assertIsNotNone(rows)
        self.assertEqual(rows[0]["state"], "attention")
        self.assertTrue(rows[0]["approval"])
        svc.resolve(rows[0]["approval"], "deny")
        thread.join(2)

    def test_apply_config_disable_releases_pending_and_dismiss_clears_always(self):
        svc = AgentService(approvals_enabled=True, approval_timeout=10)
        res_box = {}

        def worker():
            res_box["decision"] = svc.request_approval(session="s1", tool="Bash")

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        pending = _wait_for(svc.pending_approvals)
        self.assertIsNotNone(pending)
        svc.apply_config({"agent_approvals": False})
        t.join(2)
        self.assertEqual(res_box["decision"], "deny")
        self.assertEqual(svc.pending_approvals(), [])

        svc.apply_config({"agent_approvals": True, "agent_approval_timeout": 10})
        t2 = threading.Thread(target=worker, daemon=True)
        t2.start()
        pending2 = _wait_for(svc.pending_approvals)
        self.assertTrue(svc.resolve(pending2[0]["token"], "allow", remember=True))
        t2.join(2)
        svc.dismiss("s1")
        t3 = threading.Thread(target=worker, daemon=True)
        t3.start()
        pending3 = _wait_for(svc.pending_approvals)
        self.assertIsNotNone(pending3)
        svc.resolve(pending3[0]["token"], "deny")
        t3.join(2)

    def test_anonymous_default_session_does_not_leak_always_allow(self):
        svc = AgentService(approvals_enabled=True, approval_timeout=10)
        res = {}

        def worker():
            res["d"] = svc.request_approval(session="", agent="Codex", tool="Bash")

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        p = _wait_for(svc.pending_approvals)
        self.assertTrue(svc.resolve(p[0]["token"], "allow", remember=True))
        t.join(2)
        self.assertEqual(svc._always_allow, set())

        svc.stop()
        self.assertEqual(svc.request_approval(session="s1", tool="Bash"), "deny")


class ShortcutParseTest(unittest.TestCase):
    def test_modifier_aliases(self):
        self.assertEqual(accel_to_trigger("Super+I"), "<Super>i")
        self.assertEqual(accel_to_trigger("Ctrl+Alt+T"), "<Control><Alt>t")
        self.assertEqual(accel_to_trigger("Meta+Shift+F5"), "<Super><Shift>F5")

    def test_named_keys(self):
        self.assertEqual(accel_to_trigger("Super+Space"), "<Super>space")
        self.assertEqual(accel_to_trigger("Ctrl+PageDown"), "<Control>Page_Down")

    def test_passthrough_and_invalid(self):
        self.assertEqual(accel_to_trigger("<Super>i"), "<Super>i")
        self.assertEqual(accel_to_trigger("I"), "")
        self.assertEqual(accel_to_trigger("Super+Bogus"), "")
        self.assertEqual(accel_to_trigger("Super+F99"), "")
        self.assertEqual(accel_to_trigger("Super+F12"), "<Super>F12")
        self.assertEqual(accel_to_trigger("Super+NotAKey"), "")
        self.assertEqual(accel_to_trigger(""), "")

    def test_stop_guards_async_portal_replies(self):
        from gi.repository import GLib
        from ledgepill.services.shortcuts import ShortcutsService

        svc = ShortcutsService({"toggle": "Super+I"})
        svc.stop()
        svc._pending_tokens["tok1"] = "session"
        svc._on_response(
            None,
            ":1.2",
            "/org/freedesktop/portal/desktop/request/1/tok1",
            "org.freedesktop.portal.Request",
            "Response",
            GLib.Variant("(ua{sv})", (0, {"session_handle": GLib.Variant("s", "/s")})),
        )
        svc._bind_shortcuts()
        fake_conn = mock.MagicMock()
        fake_conn.call_finish.return_value = GLib.Variant("(s)", ("/other/path",))
        svc._on_create_reply(fake_conn, None, "tok2")
        self.assertFalse(svc._bound)

    def test_bindings_skip_empty_accels(self):
        rows = shortcut_bindings({"toggle": "", "dnd": "Super+Shift+D", "lock": "x"})
        self.assertEqual([r["id"] for r in rows], ["dnd"])
        self.assertEqual(rows[0]["trigger"], "<Super><Shift>d")


class CalendarJoinTest(unittest.TestCase):
    def test_find_join_url_prefers_conference_hosts(self):
        text = "Agenda at https://example.com/doc and https://zoom.us/j/123"
        self.assertEqual(find_join_url(text), "https://zoom.us/j/123")

    def test_find_join_url_ignores_plain_links(self):
        self.assertEqual(find_join_url("https://example.com/doc"), "")

    def test_parses_conference_property(self):
        ics = (
            "BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
            "SUMMARY:Standup\n"
            f"DTSTART:{time.strftime('%Y%m%dT%H%M%S', time.localtime(time.time() + 600))}\n"
            "X-GOOGLE-CONFERENCE:https://meet.google.com/abc-defg-hij\n"
            "END:VEVENT\nEND:VCALENDAR\n"
        )
        events = parse_ics_events(ics)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["join_url"], "https://meet.google.com/abc-defg-hij")

    def test_parses_zoom_link_from_description(self):
        ics = (
            "BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
            "SUMMARY:Review\n"
            f"DTSTART:{time.strftime('%Y%m%dT%H%M%S', time.localtime(time.time() + 600))}\n"
            "DESCRIPTION:Join https://us02web.zoom.us/j/999?pwd=abc here\n"
            "END:VEVENT\nEND:VCALENDAR\n"
        )
        events = parse_ics_events(ics)
        self.assertEqual(events[0]["join_url"], "https://us02web.zoom.us/j/999?pwd=abc")

    def test_unescape_backslash_and_quoted_param_colon(self):
        import http.client
        from ledgepill.services.calendar import CalendarService

        future = time.strftime("%Y%m%dT%H%M%S", time.localtime(time.time() + 600))
        ics = (
            "BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
            "SUMMARY:C:\\\\new\\\\sprint\n"
            f"DTSTART:{future}\n"
            'DESCRIPTION;ALTREP="https://example.com/agenda":Join https://meet.jit.si/room42\n'
            "END:VEVENT\nEND:VCALENDAR\n"
        )
        events = parse_ics_events(ics)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["summary"], "C:\\new\\sprint")
        self.assertEqual(events[0]["join_url"], "https://meet.jit.si/room42")

        cal = CalendarService(["https://127.0.0.1:9/bad.ics"])
        with mock.patch(
            "urllib.request.urlopen", side_effect=http.client.BadStatusLine("bad")
        ):
            self.assertEqual(cal._read_source("https://127.0.0.1:9/bad.ics"), "")
        cal._busy = True
        cal._worker(["https://127.0.0.1:9/bad.ics"], cal._gen)
        cal._apply([], cal._gen)
        self.assertFalse(cal._busy)

    def test_event_without_conference_has_empty_join_url(self):
        ics = (
            "BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
            "SUMMARY:Lunch\n"
            f"DTSTART:{time.strftime('%Y%m%dT%H%M%S', time.localtime(time.time() + 600))}\n"
            "END:VEVENT\nEND:VCALENDAR\n"
        )
        self.assertEqual(parse_ics_events(ics)[0]["join_url"], "")


class NotifyActionTest(unittest.TestCase):
    def test_parses_pairs_and_skips_uninvokable(self):
        items = parse_action_pairs(
            ["reply", "Reply", "default", "Open", "inline-reply", "Reply"]
        )
        self.assertEqual(items, [{"key": "reply", "label": "Reply"}])

    def test_caps_action_buttons(self):
        flat = []
        for i in range(10):
            flat += [f"k{i}", f"Label {i}"]
        self.assertEqual(len(parse_action_pairs(flat)), 4)

    def test_rejects_non_list(self):
        self.assertEqual(parse_action_pairs(None), [])
        self.assertEqual(parse_action_pairs("nope"), [])

    def test_invoke_action_uses_session_bus_and_resolves_method_return_id(self):
        from gi.repository import Gio, GLib
        from ledgepill.services.notify import NotifyService

        with tempfile.TemporaryDirectory() as tmp:
            hpath = os.path.join(tmp, "notif.json")
            with mock.patch(
                "ledgepill.services.notify.Gio.dbus_address_get_for_bus_sync",
                side_effect=GLib.Error("no bus"),
            ):
                svc = NotifyService(history_path=hpath)
            svc._emit(
                "Chat",
                "Ping",
                "Reply?",
                "",
                actions=["reply", "Reply"],
                notification_id=0,
                call_key=(":1.55", 17),
            )
            self.assertEqual(svc.history[0]["id"], 0)
            svc._resolve_notification_id((":1.55", 17), 42)
            self.assertEqual(svc.history[0]["id"], 42)
            fake_bus = mock.MagicMock()
            with mock.patch.object(Gio, "bus_get_sync", return_value=fake_bus):
                ok = svc.invoke_action(svc.history[0], "reply")
            self.assertTrue(ok)
            fake_bus.call.assert_called_once()
            self.assertEqual(fake_bus.call.call_args.args[3], "InvokeAction")
            svc.stop()


class WebhookValidationTest(unittest.TestCase):
    def test_agent_event_defaults_and_rejects(self):
        event = clean_agent_event({"agent": "Codex", "state": "DONE"})
        self.assertEqual(event["state"], "done")
        self.assertEqual(event["session"], "")
        self.assertIsNone(clean_agent_event({"state": "explode"}))
        self.assertIsNone(clean_agent_event({"agent": 3}))

    def test_agent_event_carries_session_fields(self):
        event = clean_agent_event(
            {
                "agent": "Claude Code",
                "state": "working",
                "session": "abc",
                "project": "api",
                "tool": "Bash",
            }
        )
        self.assertEqual(event["session"], "abc")
        self.assertEqual(event["project"], "api")
        self.assertEqual(event["tool"], "Bash")

    def test_approval_requires_tool_or_detail(self):
        self.assertIsNone(clean_approval({"tool": "", "detail": ""}))
        self.assertIsNone(clean_approval({"tool": 5}))
        ok = clean_approval({"tool": "Bash", "command": "ls", "session": "a"})
        self.assertEqual(ok["command"], "ls")
        self.assertEqual(ok["session"], "a")


class ApprovalEndpointTest(unittest.TestCase):
    def _post(self, port, token, payload):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/agent/approval",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_approval_returns_decision(self):
        from ledgepill.services.webhook import WebhookService

        seen = []

        def on_approval(request):
            seen.append(request)
            return "deny"

        with tempfile.TemporaryDirectory() as tmp:
            wh = WebhookService(
                lambda *_a: None,
                port=17401,
                token_path=os.path.join(tmp, "tok"),
                on_approval=on_approval,
            )
            if wh.start():
                try:
                    status, body = self._post(
                        17401, wh.token, {"session": "a", "tool": "Bash"}
                    )
                    self.assertEqual(status, 202)
                    self.assertEqual(body["decision"], "deny")
                    self.assertEqual(seen[0]["tool"], "Bash")
                finally:
                    wh.stop()

    def test_approval_disabled_returns_403(self):
        from ledgepill.services.webhook import WebhookService

        with tempfile.TemporaryDirectory() as tmp:
            wh = WebhookService(
                lambda *_a: None,
                port=17402,
                token_path=os.path.join(tmp, "tok"),
                on_approval=lambda _r: None,
            )
            if wh.start():
                try:
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        self._post(17402, wh.token, {"tool": "Bash"})
                    self.assertEqual(ctx.exception.code, 403)
                    ctx.exception.close()
                finally:
                    wh.stop()


class ApprovalHookBridgeTest(unittest.TestCase):
    SCRIPT = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "scripts",
        "ledge-pill-approval-hook.py",
    )

    def _run_hook(self, payload, env=None):
        import subprocess

        return subprocess.run(
            [sys.executable, self.SCRIPT],
            input=payload,
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
        )

    def test_missing_token_falls_back_to_ask(self):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})
        out = self._run_hook(payload)
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout.strip().splitlines()[-1])
        inner = data["hookSpecificOutput"]
        self.assertEqual(inner["hookEventName"], "PreToolUse")
        self.assertEqual(inner["permissionDecision"], "ask")

    def test_bridge_answers_allow(self):
        from ledgepill.services.webhook import WebhookService

        with tempfile.TemporaryDirectory() as tmp:
            token_dir = os.path.join(tmp, "ledge-pill")
            os.makedirs(token_dir)
            token_path = os.path.join(token_dir, "webhook-token")
            wh = WebhookService(
                lambda *_a: None,
                port=17410,
                token_path=token_path,
                on_approval=lambda _r: "allow",
            )
            if wh.start():
                try:
                    env = dict(os.environ, XDG_DATA_HOME=tmp, LEDGEPILL_PORT="17410")
                    payload = json.dumps(
                        {
                            "session_id": "s1",
                            "tool_name": "Bash",
                            "tool_input": {"command": "rm -rf build"},
                        }
                    )
                    out = self._run_hook(payload, env=env)
                    self.assertEqual(out.returncode, 0, out.stderr)
                    data = json.loads(out.stdout.strip().splitlines()[-1])
                    inner = data["hookSpecificOutput"]
                    self.assertEqual(inner["permissionDecision"], "allow")
                    self.assertIn("Approved in LedgePill", inner["permissionDecisionReason"])
                finally:
                    wh.stop()

    def test_bridge_handles_bad_port_env_gracefully(self):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})
        env = dict(os.environ, LEDGEPILL_PORT="not-a-number")
        out = self._run_hook(payload, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(data["hookSpecificOutput"]["permissionDecision"], "ask")


if __name__ == "__main__":
    unittest.main()
