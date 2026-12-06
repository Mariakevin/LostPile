"""Theme CSS builder for the island surface."""

from __future__ import annotations


def build_island_css(
    css_path: str,
    accent: str,
    raw_opacity: object = 1.0,
    custom_font: str = "",
) -> str:
    """Assemble the base style.css with active accent, opacity, font, and themes."""
    try:
        opacity = min(1.0, max(0.3, float(raw_opacity)))
    except (TypeError, ValueError):
        opacity = 1.0
    glass_top = min(1.0, round(opacity * 0.96, 3))
    theme_css = (
        f".island.theme-obsidian {{ background-color: rgba(12, 12, 14, {opacity}); }}\n"
        f".island.theme-liquid-glass {{ background-color: rgba(14, 16, 22, {opacity}); "
        f"background-image: linear-gradient(180deg, rgba(28, 32, 42, {glass_top}), "
        f"rgba(12, 14, 20, {opacity})); }}\n"
        f".island.theme-liquid-glass.island--media {{ background-color: rgba(14, 16, 22, {opacity}); "
        f"background-image: linear-gradient(180deg, alpha(@accent, 0.16), rgba(14, 16, 22, 0) 58%), "
        f"linear-gradient(180deg, rgba(28, 32, 42, {glass_top}), rgba(12, 14, 20, {opacity})); }}\n"
        f".island.theme-frosted {{ background-color: rgba(24, 27, 34, {opacity}); }}\n"
        f".island.theme-midnight {{ background-color: rgba(8, 12, 26, {opacity}); }}\n"
        f".island.theme-amber {{ background-color: rgba(24, 16, 10, {opacity}); }}\n"
    )
    font = (
        str(custom_font or "")
        .replace('"', "")
        .replace("\\", "")
        .replace("{", "")
        .replace("}", "")
        .replace("\n", "")
        .replace(";", "")
        .strip()
    )
    safe_accent = (
        str(accent or "#ff9f0a")
        .replace(";", "")
        .replace("{", "")
        .replace("}", "")
        .replace("\n", "")
        .strip()
        or "#ff9f0a"
    )
    font_rule = f'.island, .island * {{ font-family: "{font}"; }}\n' if font else ""
    with open(css_path) as f:
        base_css = f.read()
    return (
        f"@define-color accent {safe_accent};\n"
        f"@define-color island_bg rgba(12, 12, 14, {opacity});\n"
        + font_rule
        + base_css
        + "\n"
        + theme_css
    )
