"""Theme stock palettes and sanitized color tokens for LostPile Qt Quick UI."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor

from lostpile.core.config import DEFAULTS, VALID_THEMES, normalize_hex_color


@dataclass(frozen=True)
class ThemeTokens:
    """Color tokens passed into QML and the card-stock shader."""

    accent: str
    theme: str
    opacity: float
    top_color: QColor
    bottom_color: QColor
    border_color: QColor
    card_bg: QColor
    card_hi: QColor
    ink: QColor
    muted: QColor
    rule: QColor
    rule_strong: QColor
    slip_lo: QColor
    paper: QColor
    shadow: QColor


def _clamp_opacity(raw_op) -> float:
    try:
        opacity = float(raw_op)
    except (TypeError, ValueError):
        opacity = DEFAULTS["opacity"]
    if opacity != opacity:
        return DEFAULTS["opacity"]
    return max(0.3, min(1.0, opacity))


def _alpha_byte(alpha_0_1: float) -> int:
    return max(0, min(255, round(alpha_0_1 * 255)))


def _qrgba(r: int, g: int, b: int, alpha_0_1: float) -> QColor:
    return QColor(r, g, b, _alpha_byte(alpha_0_1))


def _hex(hex_color: str, alpha_0_1: float = 1.0) -> QColor:
    base = QColor(hex_color)
    return _qrgba(base.red(), base.green(), base.blue(), alpha_0_1)


def _with_alpha(color: QColor, alpha_0_1: float) -> QColor:
    return _qrgba(color.red(), color.green(), color.blue(), alpha_0_1)


def _dark_stock(
    top: QColor,
    bottom: QColor,
    ink_hex: str,
    paper_hex: str,
    *,
    card_bg: float,
    card_hi: float,
    border: float = 0.11,
    rule: float = 0.13,
    rule_strong: float = 0.26,
    muted: float = 0.60,
    slip_lo: float = 0.18,
    shadow: float = 0.45,
) -> dict[str, QColor]:
    """Build a dark card-stock palette that shares the cream-ink rule family."""
    ink = QColor(ink_hex)
    return {
        "top_color": top,
        "bottom_color": bottom,
        "border_color": _with_alpha(ink, border),
        "card_bg": _with_alpha(ink, card_bg),
        "card_hi": _with_alpha(ink, card_hi),
        "ink": _with_alpha(ink, 1.0),
        "muted": _with_alpha(ink, muted),
        "rule": _with_alpha(ink, rule),
        "rule_strong": _with_alpha(ink, rule_strong),
        "slip_lo": _hex("#000000", slip_lo),
        "paper": _hex(paper_hex),
        "shadow": _hex("#000000", shadow),
    }


def _palette(theme: str, op: float) -> dict[str, QColor]:
    """Return the card-stock palette for a validated theme key."""
    if theme == "obsidian":
        return _dark_stock(
            _hex("#151311", 0.97 * op),
            _hex("#0A0908", 0.99 * op),
            "#F1EBDD",
            "#0C0B0A",
            card_bg=0.05,
            card_hi=0.09,
        )
    if theme == "frosted":
        ink = QColor("#1C1913")
        return {
            "top_color": _hex("#F6F1E6", 0.96 * op),
            "bottom_color": _hex("#E4DCCB", 0.98 * op),
            "border_color": _with_alpha(ink, 0.16),
            "card_bg": _hex("#FFFFFF", 0.30),
            "card_hi": _hex("#FFFFFF", 0.55),
            "ink": _with_alpha(ink, 1.0),
            "muted": _with_alpha(ink, 0.62),
            "rule": _with_alpha(ink, 0.14),
            "rule_strong": _with_alpha(ink, 0.30),
            "slip_lo": _hex("#000000", 0.05),
            "paper": _hex("#EFE9DC"),
            "shadow": _hex("#000000", 0.35),
        }
    if theme == "midnight":
        return _dark_stock(
            _hex("#1D262D", 0.90 * op),
            _hex("#10161B", 0.96 * op),
            "#E7EEF0",
            "#121A20",
            card_bg=0.05,
            card_hi=0.09,
            border=0.12,
        )
    return _dark_stock(
        _hex("#26221B", 0.86 * op),
        _hex("#14120E", 0.94 * op),
        "#F1EBDD",
        "#17150F",
        card_bg=0.035,
        card_hi=0.075,
    )


def build_theme_tokens(cfg: dict, resolved_accent: str | None = None) -> ThemeTokens:
    """Build sanitized color tokens for the shell shader and QML widgets."""
    base = normalize_hex_color(cfg.get("accent"), DEFAULTS["accent"])
    accent = normalize_hex_color(resolved_accent, base) if resolved_accent else base
    theme = str(cfg.get("theme", DEFAULTS["theme"]))
    if theme not in VALID_THEMES:
        theme = DEFAULTS["theme"]

    op = _clamp_opacity(cfg.get("opacity", DEFAULTS["opacity"]))
    palette = _palette(theme, op)
    return ThemeTokens(accent=accent, theme=theme, opacity=op, **palette)
