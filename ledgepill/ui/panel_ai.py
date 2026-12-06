"""AI Assistant & local LLM telemetry panel."""

from __future__ import annotations

from gi.repository import GLib, Gtk, Pango

from ledgepill import config
from ledgepill.ui.draw import pick_icon
from ledgepill.ui.panel_shared import (
    _badge,
    _clear_children,
    _icon_btn,
    _scroll_box,
    _section_card,
    _section_title,
    _set_css_class,
    build_dock_tile,
)

_AI_PROVIDER_LABELS = (
    ("ollama", "Ollama"),
    ("lmstudio", "LM Studio"),
    ("claude", "Claude"),
    ("gemini", "Gemini"),
    ("openrouter", "OpenRouter"),
)


class AiDevPanel(Gtk.Box):
    """Unified AI Assistant & local LLM telemetry card."""

    def __init__(
        self,
        cfg: dict,
        ollama=None,
        productivity=None,
        desktop=None,
        clipboard=None,
        embedded: bool = False,
        on_toggle=None,
    ):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL, spacing=0 if embedded else 8
        )
        self.cfg = cfg
        self.ollama = ollama
        self.prod = productivity
        self.desktop = desktop
        self.clipboard = clipboard
        self._embedded = embedded
        self._on_toggle = on_toggle
        self._open = False
        self._pending_prompt = ""
        self._stream_status = ""
        self._stream_text = ""
        self._stream_lbl: Gtk.Label | None = None
        self._error_text = ""
        self._copy_timer = 0
        self._hook_timer = 0
        self._scroll_idle = 0
        self._focus_idle = 0
        self._sig_conns: list[tuple[object, int]] = []

        self.connect("destroy", lambda *_: self._cleanup())

        mods = self.cfg.get("modules", {})
        if mods.get("assistant", True):
            self._build_assistant()
        else:
            self._build_telemetry()

        if self.ollama is not None:
            self._sig_conns.append(
                (self.ollama, self.ollama.connect("changed", lambda *_: self.refresh()))
            )
        if self.desktop is not None:
            self._sig_conns.append(
                (
                    self.desktop,
                    self.desktop.connect("activity-changed", lambda *_: self.refresh()),
                )
            )
        if self.prod is not None:
            self._sig_conns.append(
                (self.prod, self.prod.connect("ai-reply", self._on_ai_reply))
            )
            self._sig_conns.append(
                (self.prod, self.prod.connect("ai-progress", self._on_ai_progress))
            )
            self._sig_conns.append(
                (self.prod, self.prod.connect("action-confirm", self._on_action_confirm))
            )

        self.refresh()

    def _build_telemetry(self):
        l_box = _section_card(4)
        l_head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        l_title = _section_title("Local LLM & Dev")
        l_title.set_hexpand(True)
        self.llm_badge = _badge("Offline")
        l_ref = _icon_btn("view-refresh-symbolic", "Refresh local LLM status")
        l_ref.connect("clicked", lambda *_: self.ollama and self.ollama.refresh_now())
        l_head.append(l_title)
        l_head.append(self.llm_badge)
        l_head.append(l_ref)
        self.llm_val = Gtk.Label(label="Offline", xalign=0)
        self.llm_val.add_css_class("tile-big")
        self.llm_val.set_ellipsize(Pango.EllipsizeMode.END)
        self.llm_sub = Gtk.Label(label="No active builds", xalign=0)
        self.llm_sub.add_css_class("tile-sub")
        self.llm_sub.set_ellipsize(Pango.EllipsizeMode.END)
        l_box.append(l_head)
        l_box.append(self.llm_val)
        l_box.append(self.llm_sub)
        self.append(l_box)

    def _build_assistant(self):
        container = (
            Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            if self._embedded
            else _section_card(8)
        )
        container.append(self._build_assistant_header())

        self.chat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.chat_scroll = _scroll_box(self.chat_box, 145)
        self.chat_scroll.set_visible(False)
        container.append(self.chat_scroll)

        container.append(self._build_confirm_bar())
        container.append(self._build_prompt_bar())
        container.append(self._build_quick_chips())

        if self._embedded:
            self.ai_summary = Gtk.Label(label="Click to ask", xalign=0, hexpand=True)
            self.ai_summary.add_css_class("tile-sub")
            self.ai_chev = Gtk.Image.new_from_icon_name("pan-down-symbolic")
            self.head_tile = build_dock_tile(
                pick_icon(
                    self,
                    "starred-symbolic",
                    "applications-science-symbolic",
                    "emblem-system-symbolic",
                ),
                "AI",
                self.llm_badge,
                self.ai_summary,
                chevron=self.ai_chev,
                tooltip="Click to open AI Assistant",
            )
            self.head_tile.connect("clicked", lambda *_: self.toggle_open())
            self.revealer = Gtk.Revealer()
            self.revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
            self.revealer.set_transition_duration(180)
            self.revealer.set_reveal_child(False)
            self.revealer.set_child(container)
        else:
            self.append(container)

    def _build_assistant_header(self) -> Gtk.Box:
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ai_ico = Gtk.Image.new_from_icon_name(
            pick_icon(
                self,
                "starred-symbolic",
                "applications-science-symbolic",
                "emblem-system-symbolic",
            )
        )
        ai_ico.set_pixel_size(14)
        ai_ico.add_css_class("dock-tile-icon")
        head.append(ai_ico)
        head.append(_section_title("AI Assistant"))

        self.llm_badge = _badge("Offline")
        self.llm_badge.set_halign(Gtk.Align.START)
        if not self._embedded:
            head.append(self.llm_badge)
        head.append(Gtk.Box(hexpand=True))

        self.prov_btn = Gtk.Button(label="Ollama")
        self.prov_btn.add_css_class("panel-row-btn")
        self.prov_btn.set_tooltip_text("Click to switch AI provider")
        self.prov_btn.connect("clicked", self._cycle_provider)

        self.model_btn = Gtk.Button(label="")
        self.model_btn.add_css_class("list-clear-btn")
        self.model_btn.set_tooltip_text("Click to cycle pulled local models")
        self.model_btn.connect("clicked", self._cycle_model)

        self.copy_btn = _icon_btn("edit-copy-symbolic", "Copy latest AI reply")
        self.copy_btn.connect("clicked", self._copy_last_reply)
        self.copy_btn.set_visible(False)

        self.clr_btn = Gtk.Button(label="Clear")
        self.clr_btn.add_css_class("list-clear-btn")
        self.clr_btn.connect("clicked", self._clear_chat)
        self.clr_btn.set_visible(False)

        self.agent_btn = Gtk.ToggleButton(label="Sys")
        self.agent_btn.add_css_class("panel-row-btn")
        self.agent_btn.set_tooltip_text(
            "Allow AI to read live system details and control devices. "
            "Online providers may receive this context."
        )
        self.agent_btn.set_active(bool(self.cfg.get("ai_system_control", False)))
        self.agent_btn.connect("toggled", self._on_toggle_agent)

        self.hook_btn = _icon_btn(
            "utilities-terminal-symbolic",
            "Copy coding-agent hook command (Claude Code / CLI)",
        )
        self.hook_btn.connect("clicked", self._copy_agent_hook)
        self.hook_btn.set_visible(self.clipboard is not None)

        for w in (
            self.prov_btn,
            self.model_btn,
            self.copy_btn,
            self.clr_btn,
            self.hook_btn,
            self.agent_btn,
        ):
            head.append(w)
        return head

    def _build_confirm_bar(self) -> Gtk.Box:
        self.confirm_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.confirm_box.add_css_class("ai-confirm-bar")
        self.confirm_lbl = Gtk.Label(xalign=0, hexpand=True)
        self.confirm_lbl.add_css_class("list-title")
        self.confirm_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        c_ok = Gtk.Button(label="Confirm")
        c_ok.add_css_class("panel-row-btn")
        c_ok.add_css_class("panel-row-btn--active")
        c_ok.connect("clicked", lambda *_: self._resolve_action(True))
        c_no = Gtk.Button(label="Cancel")
        c_no.add_css_class("panel-row-btn")
        c_no.add_css_class("danger-btn")
        c_no.connect("clicked", lambda *_: self._resolve_action(False))
        self.confirm_box.append(self.confirm_lbl)
        self.confirm_box.append(c_ok)
        self.confirm_box.append(c_no)
        self.confirm_box.set_visible(False)
        return self.confirm_box

    def _build_prompt_bar(self) -> Gtk.Box:
        prompt_shell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        prompt_shell.add_css_class("ai-prompt-shell")
        if self.clipboard is not None:
            paste_btn = _icon_btn(
                "edit-paste-symbolic", "Insert latest clipboard text into prompt"
            )
            paste_btn.connect("clicked", self._insert_clipboard)
            prompt_shell.append(paste_btn)
        self.ai_entry = Gtk.Entry(
            placeholder_text="Ask AI or control system…", hexpand=True
        )
        self.ai_entry.add_css_class("ai-entry")
        self.ai_entry.connect("activate", self._on_ask)

        self.ask_btn = Gtk.Button(label="Send")
        self.ask_btn.add_css_class("ai-send-btn")
        self.ask_btn.connect("clicked", self._on_ask)

        prompt_shell.append(self.ai_entry)
        prompt_shell.append(self.ask_btn)
        return prompt_shell

    def _build_quick_chips(self) -> Gtk.Box:
        self.quick_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        quick_specs = (
            (
                "System health",
                "Give a concise overview of my CPU, RAM, GPU, battery, network, and any alerts.",
            ),
            (
                "Diagnose",
                "Check systemd failed units, top CPU/RAM processes, and disk free space.",
            ),
            (
                "VRAM status",
                "Check local LLM VRAM status and active model telemetry.",
            ),
        )
        for chip_lbl, chip_prompt in quick_specs:
            qb = Gtk.Button(label=chip_lbl)
            qb.add_css_class("ai-quick-chip")
            qb.connect("clicked", lambda _b, p=chip_prompt: self._submit_prompt(p))
            self.quick_row.append(qb)
        return self.quick_row

    def set_open(self, opened: bool):
        self._open = bool(opened)
        if hasattr(self, "revealer"):
            self.revealer.set_reveal_child(self._open)
        if hasattr(self, "ai_chev"):
            self.ai_chev.set_from_icon_name(
                "pan-up-symbolic" if self._open else "pan-down-symbolic"
            )
        if self._embedded and hasattr(self, "head_tile"):
            _set_css_class(self.head_tile, "dock-tile--active", self._open)
        if self._on_toggle is not None:
            self._on_toggle("ai", self._open)
        if self._open and hasattr(self, "ai_entry"):
            if self._focus_idle:
                GLib.source_remove(self._focus_idle)
            self._focus_idle = GLib.idle_add(self._focus_entry)

    def _focus_entry(self) -> bool:
        self._focus_idle = 0
        if hasattr(self, "ai_entry") and self._open and self.ai_entry.get_mapped():
            self.ai_entry.grab_focus()
        return False

    def toggle_open(self):
        self.set_open(not self._open)

    def _on_toggle_agent(self, btn: Gtk.ToggleButton):
        self.cfg["ai_system_control"] = bool(btn.get_active())
        config.save(self.cfg)
        self._sync_ai_header()

    def _on_action_confirm(self, _svc, label: str, _cb):
        if hasattr(self, "confirm_box"):
            self.confirm_lbl.set_label(label)
            self.confirm_box.set_visible(True)
            if self._embedded and not self._open:
                self.set_open(True)

    def _resolve_action(self, approved: bool):
        if hasattr(self, "confirm_box"):
            self.confirm_box.set_visible(False)
        if self.prod is not None and hasattr(self.prod, "resolve_pending_action"):
            self.prod.resolve_pending_action(approved)

    def _cycle_provider(self, *_):
        ids = [k for k, _ in _AI_PROVIDER_LABELS]
        current = str(self.cfg.get("ai_provider", "ollama"))
        idx = ids.index(current) if current in ids else 0
        provider = ids[(idx + 1) % len(ids)]
        model = str(self.cfg.get("ai_model", "") or "").strip()
        current_pool = self._local_model_pool(current)
        next_pool = self._local_model_pool(provider)
        if model and (
            (current in ("ollama", "lmstudio") and model in current_pool)
            or (
                provider in ("ollama", "lmstudio")
                and next_pool
                and model not in next_pool
            )
        ):
            self.cfg["ai_model"] = ""
        self.cfg["ai_provider"] = provider
        config.save(self.cfg)
        self._sync_ai_header()

    def _local_model_pool(self, provider: str) -> list[str]:
        if self.ollama is None:
            return []
        if provider == "ollama":
            return list(self.ollama.models)
        if provider == "lmstudio":
            return list(self.ollama.lmstudio_models)
        return []

    def _cycle_model(self, *_):
        prov = str(self.cfg.get("ai_provider", "ollama"))
        pool = self._local_model_pool(prov)
        if len(pool) < 2:
            return
        cur = (
            self.prod.resolved_ai_model(prov)
            if self.prod is not None
            else str(self.cfg.get("ai_model", "") or pool[0])
        )
        idx = pool.index(cur) if cur in pool else 0
        self.cfg["ai_model"] = pool[(idx + 1) % len(pool)]
        config.save(self.cfg)
        self._sync_ai_header()

    def _insert_clipboard(self, *_):
        if self.clipboard is None or not getattr(self.clipboard, "history", None):
            return
        snippet = self.clipboard.history[0][:1500].strip()
        if not snippet:
            return
        cur = self.ai_entry.get_text().strip()
        text = f"{cur}\n\n{snippet}" if cur else f"Explain or summarize:\n\n{snippet}"
        self.ai_entry.set_text(text)
        self.ai_entry.grab_focus()

    def _cleanup(self):
        for svc, hid in self._sig_conns:
            if hasattr(svc, "disconnect") and hid:
                svc.disconnect(hid)
        self._sig_conns.clear()
        for attr in ("_copy_timer", "_hook_timer", "_scroll_idle", "_focus_idle"):
            src = getattr(self, attr, 0)
            if src:
                GLib.source_remove(src)
                setattr(self, attr, 0)

    def _copy_last_reply(self, *_):
        reply = self.prod.last_ai_reply if self.prod is not None else ""
        if not reply:
            return
        copied = False
        if self.clipboard is not None and hasattr(self.clipboard, "copy_text"):
            copied = self.clipboard.copy_text(reply)
        else:
            disp = self.get_display()
            if disp is not None:
                disp.get_clipboard().set(reply)
                copied = True
        if copied:
            self.copy_btn.set_tooltip_text("Copied ✓")
            if self._copy_timer:
                GLib.source_remove(self._copy_timer)
            self._copy_timer = GLib.timeout_add(
                1000,
                lambda: (
                    setattr(self, "_copy_timer", 0),
                    self.copy_btn.set_tooltip_text("Copy latest AI reply"),
                    False,
                )[2],
            )

    def _copy_agent_hook(self, *_):
        if self.clipboard is None or not hasattr(self.clipboard, "copy_text"):
            return
        cmd = 'ledge-pill --agent "Claude Code:attention:Waiting for approval"'
        if self.clipboard.copy_text(cmd):
            self.hook_btn.set_tooltip_text("Hook command copied ✓")
            if self._hook_timer:
                GLib.source_remove(self._hook_timer)
            self._hook_timer = GLib.timeout_add(
                1200,
                lambda: (
                    setattr(self, "_hook_timer", 0),
                    self.hook_btn.set_tooltip_text(
                        "Copy coding-agent hook command (Claude Code / CLI)"
                    ),
                    False,
                )[2],
            )

    def _sync_ai_summary(self, online: bool | None = None):
        if not hasattr(self, "ai_summary"):
            return
        if online is None:
            online = bool(
                self.ollama is not None
                and (self.ollama.available or self.ollama.lmstudio_available)
            )
        prov = str(self.cfg.get("ai_provider", "ollama"))
        mod = (
            self.prod.resolved_ai_model(prov)
            if self.prod is not None and hasattr(self.prod, "resolved_ai_model")
            else ""
        )
        self.ai_summary.set_label(mod or ("Click to ask" if online else "Offline"))

    def _clear_chat(self, *_):
        self._pending_prompt = ""
        self._stream_status = ""
        self._stream_text = ""
        self._error_text = ""
        if self.prod is not None and hasattr(self.prod, "clear_ai_history"):
            self.prod.clear_ai_history()
        self._sync_ai_summary()
        self._refresh_chat()

    def _submit_prompt(self, prompt: str):
        text = (prompt or "").strip()
        if not text or self.prod is None or getattr(self.prod, "_ai_busy", False):
            return
        if self._embedded and not self._open:
            self.set_open(True)
        self._pending_prompt = text
        self._stream_status = ""
        self._stream_text = ""
        self._error_text = ""
        if hasattr(self, "ask_btn"):
            self.ask_btn.set_label("Stop")
            self.ask_btn.set_tooltip_text("Stop generation")
        self._sync_ai_summary()
        self._refresh_chat()
        self.prod.ask_ai(text)

    def _on_ask(self, *_):
        if self.prod is None:
            return
        if getattr(self.prod, "_ai_busy", False):
            if hasattr(self.prod, "cancel_ai"):
                self.prod.cancel_ai()
            return
        prompt = self.ai_entry.get_text().strip()
        if not prompt:
            return
        self.ai_entry.set_text("")
        self._submit_prompt(prompt)

    def _on_ai_progress(self, _svc, status: str, partial: str):
        if not self._pending_prompt:
            return
        if status:
            self._stream_status = status
        if partial:
            self._stream_text = partial
        if self._stream_lbl is not None:
            self._stream_lbl.set_label(self._live_bubble_text())
            vadj = self.chat_scroll.get_vadjustment()
            if self._scroll_idle:
                GLib.source_remove(self._scroll_idle)
            self._scroll_idle = GLib.idle_add(self._scroll_chat_bottom, vadj)

    def _live_bubble_text(self) -> str:
        if self._stream_text:
            return self._stream_text
        if self._stream_status:
            return f"⚙ {self._stream_status}"
        return "Thinking…"

    def _on_ai_reply(self, _svc, reply: str, ok: bool):
        self._pending_prompt = ""
        self._stream_status = ""
        self._stream_text = ""
        self._error_text = "" if ok else reply
        if hasattr(self, "ask_btn"):
            self.ask_btn.set_label("Send")
            self.ask_btn.set_tooltip_text("Send prompt")
            self.ask_btn.set_sensitive(True)
        self._sync_ai_summary()
        self._refresh_chat()

    def _sync_ai_header(self):
        if not hasattr(self, "prov_btn"):
            return
        if hasattr(self, "agent_btn"):
            active = bool(self.cfg.get("ai_system_control", False))
            if self.agent_btn.get_active() != active:
                self.agent_btn.handler_block_by_func(self._on_toggle_agent)
                self.agent_btn.set_active(active)
                self.agent_btn.handler_unblock_by_func(self._on_toggle_agent)
            _set_css_class(self.agent_btn, "panel-row-btn--active", active)
        prov = str(self.cfg.get("ai_provider", "ollama"))
        label_map = dict(_AI_PROVIDER_LABELS)
        self.prov_btn.set_label(label_map.get(prov, prov.title()))
        model_name = (
            self.prod.resolved_ai_model(prov)
            if self.prod is not None and hasattr(self.prod, "resolved_ai_model")
            else str(self.cfg.get("ai_model", "") or "")
        )
        self.model_btn.set_label(model_name[:14] if model_name else "default")
        self.model_btn.set_visible(prov in ("ollama", "lmstudio") and bool(model_name))
        history = list(getattr(self.prod, "ai_history", [])) if self.prod else []
        has_reply = bool(self.prod and getattr(self.prod, "last_ai_reply", ""))
        self.copy_btn.set_visible(has_reply)
        self.clr_btn.set_visible(
            bool(history or self._pending_prompt or self._error_text)
        )

    @staticmethod
    def _make_chat_bubble(
        role_text: str | None,
        content: str,
        *,
        is_user: bool = False,
        selectable: bool = False,
    ) -> tuple[Gtk.Box, Gtk.Label]:
        bubble = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        bubble.add_css_class("chat-bubble-user" if is_user else "chat-bubble-ai")
        if role_text:
            role_lbl = Gtk.Label(label=role_text, xalign=0)
            role_lbl.add_css_class("tile-sub")
            bubble.append(role_lbl)
        lbl = Gtk.Label(label=content, xalign=0)
        lbl.add_css_class("list-title" if is_user else "list-sub")
        lbl.set_wrap(True)
        lbl.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lbl.set_max_width_chars(46)
        if selectable:
            lbl.set_selectable(True)
        bubble.append(lbl)
        return bubble, lbl

    def _refresh_chat(self):
        if not hasattr(self, "chat_box"):
            return
        self._sync_ai_header()
        self._stream_lbl = None
        _clear_children(self.chat_box)
        history = list(getattr(self.prod, "ai_history", [])) if self.prod else []
        show_chat = bool(history or self._pending_prompt or self._error_text)
        self.chat_scroll.set_visible(show_chat)
        if hasattr(self, "quick_row"):
            self.quick_row.set_visible(not show_chat)
        if not show_chat:
            return

        for msg in history[-6:]:
            is_user = msg.get("role") == "user"
            bubble, _ = self._make_chat_bubble(
                "You" if is_user else "AI",
                msg.get("content", ""),
                is_user=is_user,
                selectable=True,
            )
            self.chat_box.append(bubble)

        if self._pending_prompt:
            q_bubble, _ = self._make_chat_bubble(
                "You", self._pending_prompt, is_user=True
            )
            t_bubble, t_lbl = self._make_chat_bubble("AI", self._live_bubble_text())
            self._stream_lbl = t_lbl
            self.chat_box.append(q_bubble)
            self.chat_box.append(t_bubble)
        elif self._error_text:
            e_bubble, _ = self._make_chat_bubble(
                None, self._error_text, selectable=True
            )
            self.chat_box.append(e_bubble)

        vadj = self.chat_scroll.get_vadjustment()
        if self._scroll_idle:
            GLib.source_remove(self._scroll_idle)
        self._scroll_idle = GLib.idle_add(self._scroll_chat_bottom, vadj)

    def _scroll_chat_bottom(self, vadj) -> bool:
        self._scroll_idle = 0
        vadj.set_value(max(0.0, vadj.get_upper() - vadj.get_page_size()))
        return False

    def refresh(self):
        online = bool(
            self.ollama is not None
            and (self.ollama.available or self.ollama.lmstudio_available)
        )
        run_det = (
            list(getattr(self.ollama, "running_details", []) or [])
            if self.ollama is not None
            else []
        )
        lms_loaded = (
            list(getattr(self.ollama, "lmstudio_loaded", []) or [])
            if self.ollama is not None
            else []
        )
        dev_parts = []
        if run_det:
            d0 = run_det[0]
            if d0.get("vram_gb", 0) > 0:
                dev_parts.append(f"{d0['vram_gb']:.1f}G VRAM ({d0['vram_pct']}% GPU)")
        if self.ollama is not None and self.ollama.tokens_per_sec > 0:
            dev_parts.append(f"{self.ollama.tokens_per_sec:.1f} tok/s")
        elif not dev_parts and self.ollama is not None and self.ollama.models:
            dev_parts.append(self.ollama.models[0])
        if self.desktop is not None:
            for attr in ("agent_activity", "package_activity", "build_activity"):
                val = getattr(self.desktop, attr, "")
                if val:
                    dev_parts.append(val)

        if hasattr(self, "llm_badge"):
            _set_css_class(self.llm_badge, "section-badge--accent", online)
            if online:
                if run_det:
                    d0 = run_det[0]
                    lbl_txt = (
                        f"GPU {d0['vram_pct']}%" if d0.get("vram_gb", 0) > 0 else "CPU"
                    )
                elif self.ollama.available:
                    lbl_txt = "Ready"
                elif lms_loaded:
                    lbl_txt = "LM Loaded"
                else:
                    lbl_txt = "LM Studio"
                self.llm_badge.set_label(lbl_txt)
            else:
                self.llm_badge.set_label("Offline")
            tip = []
            if run_det:
                d0 = run_det[0]
                meta = " · ".join(
                    p
                    for p in (
                        d0.get("parameter_size", ""),
                        d0.get("quantization", ""),
                        f"ctx {d0['context_length']}"
                        if d0.get("context_length")
                        else "",
                    )
                    if p
                )
                tip.append(f"Loaded: {d0['name']}" + (f" ({meta})" if meta else ""))
            elif self.ollama is not None and self.ollama.running_models:
                tip.append(f"Loaded: {self.ollama.running_models[0]}")
            elif lms_loaded:
                tip.append(f"LM Studio loaded: {lms_loaded[0]}")
            tip.extend(dev_parts)
            self.llm_badge.set_tooltip_text(
                "\n".join(tip) if tip else "Local LLM status"
            )

        if hasattr(self, "llm_val"):
            if online:
                if self.ollama.running_models:
                    self.llm_val.set_label(self.ollama.running_models[0])
                elif self.ollama.models:
                    self.llm_val.set_label(f"{len(self.ollama.models)} models")
                elif self.ollama.lmstudio_available:
                    self.llm_val.set_label(
                        self.ollama.lmstudio_models[0]
                        if self.ollama.lmstudio_models
                        else "LM Studio"
                    )
                else:
                    self.llm_val.set_label("Ready")
            else:
                self.llm_val.set_label("Offline")
            self.llm_sub.set_label(
                " · ".join(dev_parts) if dev_parts else "No active builds"
            )

        self._sync_ai_summary(online)
        self._refresh_chat()
