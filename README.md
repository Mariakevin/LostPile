# LostPile

A clean-slate **Linux desktop Dynamic Island** built step by step with Python, GTK4, `gtk4-layer-shell`, and a modular architecture ready for native Rust acceleration.

## Current Milestone: Step 1 (Minimal Core Island)

- **Top-edge island**: Anchors to the top center on Wayland via `zwlr_layer_shell_v1` (`KDE Plasma`, `Hyprland`, `Sway`, `Niri`) with a borderless floating fallback on other Linux compositors.
- **Collapsed pill**: Minimal status dot + minute-aligned clock (`24h` or `12h`).
- **Expanded card**: Smooth `GdkFrameClock` spring morph on left-click/right-click or `lost-pile --toggle`; collapses on right-click (when expanded), outside click, or `Escape`.
- **Single-instance CLI**: `lost-pile`, `--toggle`, `--print-config`, `--quit`, `--version`.

## Running

```bash
python3 -m lostpile
python3 -m lostpile --toggle
python3 -m lostpile --quit
```

## Testing

```bash
python3 -m unittest discover tests -v
```
