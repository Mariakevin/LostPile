"""CSS generation for LostPile UI widgets."""

from __future__ import annotations

import math

from lostpile.core.config import DEFAULTS, normalize_hex_color


def build_css(cfg: dict) -> str:
    """Build sanitized GTK4 CSS from normalized configuration values."""
    accent = normalize_hex_color(cfg.get("accent"), DEFAULTS["accent"])
    try:
        opacity = float(cfg.get("opacity", DEFAULTS["opacity"]))
    except (TypeError, ValueError):
        opacity = DEFAULTS["opacity"]
    if not math.isfinite(opacity) or not (0.3 <= opacity <= 1.0):
        opacity = DEFAULTS["opacity"]

    return f"""
@define-color lp_accent {accent};
@define-color lp_bg rgba(11, 11, 15, {opacity:.3f});
@define-color lp_card rgba(255, 255, 255, 0.055);
@define-color lp_border rgba(255, 255, 255, 0.12);
@define-color lp_ink #f3f4f6;
@define-color lp_muted rgba(243, 244, 246, 0.62);

window.lostpile-window {{
  background: transparent;
}}

.lostpile-shell {{
  background: @lp_bg;
  border: 1px solid @lp_border;
  border-radius: 24px;
  color: @lp_ink;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
  transition: border-color 180ms ease, border-radius 200ms ease;
}}

.lostpile-shell:hover {{
  border-color: alpha(@lp_accent, 0.48);
}}

.lostpile-shell.lostpile-shell--expanded {{
  border-radius: 28px;
  border-color: alpha(@lp_accent, 0.35);
}}

.lostpile-pill {{
  padding: 7px 16px;
}}

.lostpile-dot {{
  color: @lp_accent;
  font-size: 11px;
}}

.lostpile-clock {{
  font-size: 13.5px;
  font-weight: 700;
  letter-spacing: 0.4px;
  font-feature-settings: "tnum";
  color: @lp_ink;
}}

.lostpile-card {{
  padding: 16px 18px 18px 18px;
}}

.lostpile-brand {{
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.5px;
  color: @lp_ink;
}}

.lostpile-date {{
  font-size: 12px;
  color: @lp_muted;
}}

.lostpile-close {{
  min-width: 24px;
  min-height: 24px;
  padding: 0 6px;
  border-radius: 99px;
  background: @lp_card;
  color: @lp_ink;
  border: 1px solid rgba(255, 255, 255, 0.08);
}}

.lostpile-close:hover {{
  background: alpha(@lp_accent, 0.22);
  border-color: alpha(@lp_accent, 0.50);
}}

.lostpile-card-time {{
  font-size: 28px;
  font-weight: 700;
  letter-spacing: 0.6px;
  font-feature-settings: "tnum";
  color: @lp_ink;
}}

.lostpile-pile-box {{
  background: @lp_card;
  border: 1px dashed rgba(255, 255, 255, 0.16);
  border-radius: 16px;
  padding: 14px 16px;
}}

.lostpile-pile-title {{
  font-size: 13px;
  font-weight: 600;
  color: @lp_ink;
}}

.lostpile-pile-sub {{
  font-size: 12px;
  color: @lp_muted;
}}
"""
